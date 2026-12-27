"""Project committed order changes onto the monitor's public event schema."""
import json
from sqlalchemy import func, select

from backend.models import ProtocolEvent


def emit(db, order, kind, **fields):
    db.flush()
    seq = (db.scalar(select(func.max(ProtocolEvent.seq)).where(
        ProtocolEvent.order_id == order.id)) or 0) + 1
    event = dict(order=order.id, seq=seq, kind=kind, auth=order.auth_id,
                 epoch=order.reauth_epoch, **fields)
    db.add(ProtocolEvent(order_id=order.id, seq=seq, event_json=json.dumps(event, sort_keys=True)))


def load_events(db, order_id):
    query = select(ProtocolEvent.event_json).where(
        ProtocolEvent.order_id == order_id).order_by(ProtocolEvent.seq)
    return [json.loads(text) for text in db.scalars(query)]
