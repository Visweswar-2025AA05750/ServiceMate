"""Conversation state kept OUTSIDE the LLM, persisted per customer so a pending confirmation survives a restart."""
import json
import re
from dataclasses import asdict, dataclass, field

from . import config


@dataclass
class ConversationState:
    customer_id: str
    session_id: str = ""
    session_date: str = ""
    turn: int = 0
    intent: str = None
    slots: dict = field(default_factory=dict)          # slots accumulated across turns (multi-turn slot filling)
    pending_action: dict = None                        # {tool,args,created_date,lang}  awaiting yes/no
    pending_memory: list = None                        # [{key,value}] awaiting consent
    history: list = field(default_factory=list)        # [{role,text}] short-term memory (this session only)
    summary_of_last_session: str = ""

    def to_dict(self):
        return asdict(self)


def _path(cid):
    return config.DATA_DIR / "state" / f"{cid}.json"


def load(cid):
    p = _path(cid)
    if p.exists():
        return ConversationState(**json.loads(p.read_text()))
    return ConversationState(customer_id=cid)


def save(st):
    p = _path(st.customer_id)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(st.to_dict(), ensure_ascii=False, indent=1))


def scrub(st, terms):
    """Remove forgotten content from history/slots/pending so 'forget' leaves no copy in state."""
    terms = [t.lower() for t in terms if t and len(t) > 2]
    if not terms:
        return
    st.history = [h for h in st.history if not any(t in h["text"].lower() for t in terms)]
    if st.pending_memory:
        st.pending_memory = [m for m in st.pending_memory
                             if not any(t in (m["key"] + m["value"]).lower() for t in terms)] or None
