"""ServiceMate conversation manager: understand -> (route) -> plan/act (ReAct) -> confirm -> respond."""
import datetime as dt
import json
import time
import uuid

from . import (baseline, config, context, db, lang as L, logger, memory, react, schema, state as state_mod,
               tools)
from .llm import LLM, count_tokens

FIELD_NAMES = {"pet_name": ("pet's name", "pet ka naam"), "service": ("service (bath, haircut, nail trim, full groom)", "service (bath, haircut, nail trim, full groom)"),
               "date": ("date", "tarikh"), "time": ("time", "samay"), "booking_id": ("booking ID (e.g. BK-0001)", "booking ID (jaise BK-0001)")}


def T(key, lang, **kw):
    en, hi = TEMPLATES[key]
    return (hi if lang in ("hi-en", "hi") and hi else en).format(**kw)


TEMPLATES = {
    "greet": ("Hello! I'm ServiceMate, the assistant for PawsPlus Pet Grooming. I can check slots, book or cancel grooming and show your bookings. How can I help?",
              "Namaste! Main ServiceMate hoon, PawsPlus Pet Grooming ka assistant. Main slots check, booking aur cancel kar sakta hoon. Bataiye, kya madad karoon?"),
    "welcome_back": ("Welcome back! I have your saved preference: {p}.", "Wapas swagat hai! Aapki saved preference: {p}."),
    "ask_missing": ("To continue I need your {fields}.", "Aage badhne ke liye mujhe aapka {fields} chahiye."),
    "oos": ("Sorry, I can only help with PawsPlus grooming: slots, booking, cancelling, your bookings, prices and hours.",
            "Maaf kijiye, main sirf PawsPlus grooming mein madad kar sakta hoon: slots, booking, cancel, aapki bookings, price aur timing."),
    "confirm_book": ("I can book {svc} for {pet} on {date} at {time} (₹{price}). Shall I go ahead? (yes/no)",
                     "Main {pet} ke liye {date} ko {time} par {svc} book kar sakta hoon (₹{price}). Confirm karoon? (haan/nahi)"),
    "confirm_cancel": ("I can cancel booking {bid}.{fee} Shall I go ahead? (yes/no)",
                       "Main booking {bid} cancel kar sakta hoon.{fee} Confirm karoon? (haan/nahi)"),
    "booked": ("Done - booking {bid} is confirmed: {svc} for {pet} on {date} at {time} (₹{price}).{dup}",
               "Ho gaya - booking {bid} confirm hai: {pet} ka {svc}, {date} ko {time} par (₹{price}).{dup}"),
    "cancelled": ("Done - booking {bid} is cancelled.{fee}", "Ho gaya - booking {bid} cancel ho gayi.{fee}"),
    "aborted": ("Okay, I won't go ahead. Nothing was changed.", "Theek hai, main aage nahi badhunga. Kuch change nahi hua."),
    "nothing_pending": ("There is nothing waiting for confirmation.", "Abhi confirm karne ke liye kuch pending nahi hai."),
    "backend_down": ("I couldn't reach the booking system after several tries, so nothing was changed. Please try again in a few minutes.",
                     "Booking system se connect nahi ho paya, isliye kuch change nahi hua. Kuch der baad dobara try kijiye."),
    "failed": ("I wasn't able to complete that, and nothing was changed.", "Main ye poora nahi kar paya aur kuch change nahi hua."),
    "mem_ask": ("You mentioned: {items}. Shall I remember this for next time? (yes/no)",
                "Aapne bataya: {items}. Kya main ise agli baar ke liye yaad rakhoon? (haan/nahi)"),
    "mem_saved": ("Saved: {items}.", "Save ho gaya: {items}."),
    "mem_declined": ("No problem, I won't save it.", "Theek hai, main save nahi karunga."),
    "mem_none": ("I don't have any saved preferences for you.", "Mere paas aapki koi saved preference nahi hai."),
    "mem_ask_what": ("Tell me what you'd like me to remember (for example: your preferred time of day).",
                     "Bataiye kya yaad rakhna hai (jaise aapka pasandeeda samay)."),
    "forgot": ("Done - I've forgotten: {items}.", "Ho gaya - maine bhula diya: {items}."),
    "forgot_none": ("I don't have anything saved that matches that.", "Mere paas is se match karta kuch saved nahi hai."),
    "expired": ("Your earlier unconfirmed request ({s}) was dropped; nothing was changed.",
                "Aapki pehli unconfirmed request ({s}) hata di gayi; kuch change nahi hua."),
}


def faq_answer(topic, service):
    if topic == "hours":
        return db.HOURS_TEXT
    if service in db.SERVICES:
        s = db.SERVICES[service]
        return f"{s['name']} costs ₹{s['price']}."
    return "Prices: " + "; ".join(f"{v['name']} ₹{v['price']}" for v in db.SERVICES.values()) + \
           f". Cancelling within 24 hours of the appointment costs ₹{db.LATE_CANCEL_FEE}."


class ServiceMate:
    def __init__(self, customer_id, session_date, llm=None, mode=None):
        cust = db.get_customer(customer_id)
        if not cust:
            raise ValueError("unknown customer")
        self.cid, self.today = customer_id, dt.date.fromisoformat(session_date)
        self.llm, self.mode = llm or LLM(), mode or config.MODE
        self.pets = tools.get_pets(customer_id)
        self.pet_names = [p["name"] for p in self.pets]
        self.ctx = tools.ToolCtx(customer_id, self.today)
        self.trace, self.notice = [], None
        logger.set_context(session=uuid.uuid4().hex[:8], customer=customer_id, turn=0,
                           names=[cust["name"]] + self.pet_names)
        st = self.state = state_mod.load(customer_id)
        pa = st.pending_action
        if pa and pa.get("created_date") != str(self.today):      # stale pending request from an earlier day
            self.notice = T("expired", pa.get("lang", "en"), s=f"{pa['tool']} on {pa['created_date']}")
            st.pending_action = None
        st.session_id, st.session_date, st.turn, st.history, st.slots, st.intent = \
            logger._ctx["session"], str(self.today), 0, [], {}, None
        state_mod.save(st)
        logger.log("session_start", mode=self.mode, restored_pending=bool(st.pending_action),
                   prompt_version=config.SYSTEM_PROMPT_VERSION, nlu_style=config.NLU_STYLE,
                   normalize=config.NORMALIZE_HINGLISH, history=config.HISTORY_STRATEGY,
                   tokenizer=__import__("servicemate.llm", fromlist=["x"]).tokenizer_name())

    # ------------------------------------------------------------------------------------ prompts
    def _system(self, kind):
        base = (config.PROMPT_DIR / f"system_{config.SYSTEM_PROMPT_VERSION}.txt").read_text()
        if kind == "nlu":
            return base + "\n" + (config.PROMPT_DIR / f"nlu_{'few' if config.NLU_STYLE == 'few' else 'zero'}.txt").read_text()
        return base + "\n" + (config.PROMPT_DIR / "react.txt").read_text().replace("{{TOOLS}}", react.tool_text())

    def _header(self, text, intent, norm):
        st = self.state
        facts = memory.retrieve(self.cid, text, intent, today=self.today)
        parts = {"session_date": str(self.today), "pets": ", ".join(self.pet_names),
                 "memory": "; ".join(memory.fact_str(f) for f in facts),
                 "state": json.dumps({"intent": st.intent, "slots": st.slots}) if st.slots else "",
                 "history": context.build_history(st, config.HISTORY_STRATEGY, config.HISTORY_WINDOW_TURNS),
                 "normalized_hint": norm or "", "user_message": text}
        return parts

    # ------------------------------------------------------------------------------------- NLU
    def understand(self, text, norm):
        system = self._system("nlu")
        parts = self._header(text, None, norm)
        block, rep = context.assemble(system, parts, config.CONTEXT_BUDGET, config.REPLY_RESERVE, config.BUDGET_POLICY)
        logger.log("context_budget", **rep)
        stage, errs_all = "llm", []
        res = self.llm.chat(system, block, temperature=config.TEMP_NLU, max_tokens=300, purpose="nlu")
        clean, errs = schema.validate_nlu(schema.parse_json(res.text))
        if errs:
            errs_all += errs
            res = self.llm.chat(system, block + f"\nPREVIOUS_OUTPUT_ERRORS: {errs}. Return corrected JSON only.",
                                temperature=0.0, max_tokens=300, purpose="nlu_retry")
            clean, errs = schema.validate_nlu(schema.parse_json(res.text))
            stage = "retry"
        if errs:
            errs_all += errs
            clean, stage = schema.fallback_nlu(norm or text, self.today, self.pet_names), "rules_fallback"
        logger.log("nlu_result", intent=clean["intent"], stage=stage, errors=errs_all,
                   filled=[k for k, v in clean["slots"].items() if v])
        return clean, stage

    # ------------------------------------------------------------------------------------- turn
    def handle_turn(self, text):
        st = self.state
        st.turn += 1
        logger.set_context(turn=st.turn)
        logger.reset_usage()
        t0 = time.perf_counter()
        lang, ratio = L.detect(text)
        logger.log("turn_start", language=lang, hindi_ratio=ratio, user_tokens=count_tokens(text),
                   **({"text": logger.redact(text)} if config.LOG_TEXT else {}))
        trace = {"turn": st.turn, "lang": lang, "route": None, "nlu": None, "steps": []}
        reply = self._route(text, lang, trace)
        if self.notice:
            reply, self.notice = self.notice + " " + reply, None
        shown = "(forget request processed)" if trace.get("no_history") else text
        st.history += [{"role": "user", "text": shown}, {"role": "assistant", "text": "(forget confirmation)" if trace.get("no_history") else reply}]
        state_mod.save(st)
        u = logger.get_usage()
        logger.log("turn_end", route=trace["route"], intent=(trace["nlu"] or {}).get("intent"),
                   latency_s=round(time.perf_counter() - t0, 4), llm_calls=u["calls"], prompt_tokens=u["prompt"],
                   completion_tokens=u["completion"], reply_tokens=count_tokens(reply))
        trace["reply"], trace["usage"] = reply, u
        self.trace.append(trace)
        return reply

    def _route(self, text, lang, trace):
        st = self.state
        yn = L.yes_no(text)
        if yn and st.pending_memory:
            trace["route"] = "memory_consent"
            return self._memory_consent(yn == "yes", lang)
        if yn and st.pending_action:
            trace["route"] = "confirm_action"
            return self._execute_pending(yn == "yes", lang, trace)
        if yn:
            trace["route"] = "yes_no_without_pending"
            return T("nothing_pending", lang)
        st.pending_memory = None
        st.pending_action = None                    # a new request abandons any unconfirmed one
        norm = None
        if lang != "en" and config.NORMALIZE_HINGLISH:
            norm = L.normalize(text)
            logger.log("normalize", raw_tokens=count_tokens(text), norm_tokens=count_tokens(norm))
        nlu, stage = self.understand(text, norm)
        trace["nlu"], trace["nlu_stage"] = nlu, stage
        reply_lang = "hi-en" if lang in ("hi-en", "hi") else "en"
        intent = nlu["intent"]
        # multi-turn slot filling: a follow-up like "3pm" continues the pending request
        if st.intent in ("book", "cancel", "check_availability") and \
                (intent == st.intent or (intent == "out_of_scope" and any(nlu["slots"].values()))):
            intent = nlu["intent"] = st.intent
            nlu["slots"] = {**st.slots, **{k: v for k, v in nlu["slots"].items() if v}}
        trace["route"] = intent
        extra = ""
        if "faq" in nlu["secondary_intents"] and intent != "faq":
            extra = "\n" + faq_answer(nlu["faq_topic"], nlu.get("faq_service") or nlu["slots"]["service"])

        if intent == "greeting":
            r = T("greet", reply_lang)
            f = memory.retrieve(self.cid, "", "greeting", k=1, today=self.today)
            return r + (" " + T("welcome_back", reply_lang, p=memory.fact_str(f[0])) if f else "")
        if intent == "out_of_scope":
            st.intent, st.slots = None, {}
            return T("oos", reply_lang)
        if intent == "faq":
            return faq_answer(nlu["faq_topic"], nlu["slots"]["service"])
        if intent == "memory_query":
            return self._describe_memory(reply_lang)
        if intent == "forget":
            trace["no_history"] = True
            return self._forget(nlu.get("forget_text") or text, reply_lang)
        if intent == "preference":
            c = nlu["memory_candidates"]
            if not c:
                return T("mem_ask_what", reply_lang)
            st.pending_memory = c
            return T("mem_ask", reply_lang, items="; ".join(f"{x['key']}={x['value']}" for x in c))
        if intent == "list_bookings":
            r = tools.safe_call(self.ctx, "list_my_bookings", {})
            return self._fmt_bookings(r, reply_lang) + extra

        # ---- request types that need slots ----
        s = nlu["slots"]
        if intent == "book" and not s.get("pet_name") and len(self.pets) == 1:
            s["pet_name"] = self.pet_names[0]
            trace["assumed_pet"] = True
        miss = schema.missing_slots(nlu)
        if miss:
            st.intent, st.slots = intent, s
            fields = ", ".join(FIELD_NAMES[m][0 if reply_lang == "en" else 1] for m in miss)
            return T("ask_missing", reply_lang, fields=fields) + extra
        if intent == "check_availability":
            r = tools.safe_call(self.ctx, "check_slots", {"date": s["date"]})
            st.intent, st.slots = None, {}
            if not r["ok"]:
                return self._error_text(r, reply_lang) + extra
            ft = r["data"]["free_times"]
            return (f"Free start times on {s['date']}: {', '.join(ft)}." if ft else f"No free slots on {s['date']}.") + extra
        # book / cancel -> rule pre-check, then agent
        if intent == "book" and s.get("time"):
            try:
                tools.validate_booking_args(self.ctx, {k: s[k] for k in ("pet_name", "service", "date", "time")})
            except tools.ToolError as e:
                trace["route"] = "refused_by_rule"
                st.intent, st.slots = None, {}
                return ("Maaf kijiye, " if reply_lang == "hi-en" else "") + e.message + extra
        st.intent, st.slots = None, {}
        if self.mode == "baseline":
            out = baseline.run_baseline(self.ctx, nlu)
        else:
            header = "\n".join(f"{k.upper()}: {v}" for k, v in self._header(text, intent, norm).items()
                               if k in ("session_date", "pets", "memory") and v)
            out = react.run_react(self.llm, self._system("react"), self.ctx, nlu, header)
        trace["steps"] = out["steps"]
        if out["status"] == "pending":
            p = out["pending"]
            st.pending_action = {**p, "created_date": str(self.today), "lang": reply_lang}
            return self._confirm_text(p, reply_lang) + extra
        if out["status"] == "final":
            txt = react.guard_final(out["text"], executed_change=False)
            if txt is None:
                trace["guard_blocked_success_claim"] = True
                txt = T("failed", reply_lang)
            return txt + extra
        return T("backend_down" if out.get("backend_down") else "failed", reply_lang) + extra

    # -------------------------------------------------------------------------------- helpers
    def _confirm_text(self, p, lang):
        a = p["args"]
        if p["tool"] == "book_grooming":
            sv = db.SERVICES[a["service"]]
            return T("confirm_book", lang, svc=sv["name"], pet=a["pet_name"], date=a["date"], time=a["time"], price=sv["price"])
        _, fee = tools._check_cancel(self.ctx, a)
        f = f" A late-cancellation fee of ₹{fee} applies (appointment within 24 hours)." if fee else ""
        return T("confirm_cancel", lang, bid=a["booking_id"].upper(), fee=f)

    def _execute_pending(self, yes, lang_in, trace):
        st = self.state
        pa, st.pending_action = st.pending_action, None
        lang = pa.get("lang", "en")
        if not yes:
            return T("aborted", lang)
        r = tools.safe_call(self.ctx, pa["tool"], pa["args"])
        trace["steps"] = [{"action": {"tool": pa["tool"], "args": pa["args"]}, "observation": {"ok": r["ok"]}}]
        if not r["ok"]:                                  # NEVER claim success that did not happen
            return self._error_text(r, lang)
        d = r["data"]
        if pa["tool"] == "book_grooming":
            sv = db.SERVICES[d["service"]]["name"]
            dup = " (You had already booked this - no duplicate was made.)" if d.get("duplicate") else ""
            return T("booked", lang, bid=d["booking_id"], svc=sv, pet=d["pet"], date=d["date"], time=d["time"],
                     price=d["price_inr"], dup=dup)
        fee = f" A late-cancellation fee of ₹{d['fee_inr']} applies." if d.get("fee_inr") else ""
        return T("cancelled", lang, bid=d["booking_id"], fee=fee)

    def _error_text(self, r, lang):
        e = r["error"]
        if e["code"] in ("backend_unavailable", "circuit_open"):
            return T("backend_down", lang)
        msg = e["message"]
        ft = (e.get("details") or {}).get("free_times")
        if ft:
            msg += f" Free times that day: {', '.join(ft)}."
        return ("Maaf kijiye, " if lang == "hi-en" else "") + msg + " Nothing was changed."

    def _fmt_bookings(self, r, lang):
        if not r["ok"]:
            return self._error_text(r, lang)
        b = r["data"]["bookings"]
        if not b:
            return "You have no upcoming bookings."
        return "Your upcoming bookings: " + "; ".join(
            f"{x['id']}: {db.SERVICES[x['service']]['name']} for {x['pet']} on {x['date']} at {x['time']}" for x in b) + "."

    def _recent_bookings(self, n=3):
        c = db.conn()
        rows = c.execute("""SELECT b.id,p.name pet,b.service,b.date,b.time,b.status FROM bookings b JOIN pets p ON p.id=b.pet_id
                            WHERE b.customer_id=? ORDER BY b.date DESC, b.time DESC LIMIT ?""", (self.cid, n)).fetchall()
        c.close()
        return rows

    def _describe_memory(self, lang):
        facts = memory.load(self.cid)["facts"]
        parts = []
        parts.append("Saved preferences: " + "; ".join(memory.fact_str(f) for f in facts) + "." if facts else T("mem_none", lang))
        rb = self._recent_bookings()
        if rb:
            parts.append("From your booking history: " + "; ".join(
                f"{r['id']} {db.SERVICES[r['service']]['name']} for {r['pet']} on {r['date']} {r['time']} ({r['status']})" for r in rb) + ".")
        parts.append("I only save preferences after you say yes, and you can ask me to forget any of them.")
        return " ".join(parts)

    def _memory_consent(self, yes, lang):
        st = self.state
        c, st.pending_memory = st.pending_memory, None
        if not yes:
            return T("mem_declined", lang)
        out = []
        for x in c:
            r = memory.upsert(self.cid, x["key"], x["value"], self.today)
            out.append(f"{x['key']}={x['value']}" + (" (updated)" if r == "updated" else ""))
        return T("mem_saved", lang, items="; ".join(out))

    def _forget(self, what, lang):
        before = memory.load(self.cid)["facts"]
        removed = memory.forget(self.cid, text=what)
        if not removed:
            return T("forgot_none", lang)
        terms = []
        for f in before:
            if f["key"] in removed:
                terms += [w for w in (f["value"] + " " + f["key"].replace(":", " ")).split() if len(w) > 3]
        state_mod.scrub(self.state, terms)
        return T("forgot", lang, items=", ".join(removed))
