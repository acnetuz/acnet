"""JSON views of domain entities. Enum values are serialized via str() (StrEnum values)."""

from __future__ import annotations

from collections.abc import Mapping

from acnet.domain.custom_domain import CustomDomain, dns_records
from acnet.domain.forwarding import Forwarding
from acnet.domain.institution import Institution
from acnet.domain.mailbox import Mailbox
from acnet.domain.names import Name
from acnet.domain.outbound import OutboundRequest
from acnet.domain.transfer import Transfer
from acnet.domain.user import User


def name_view(name: Name | None) -> dict[str, str] | None:
    return None if name is None else {"first": name.first, "last": name.last}


def institution_view(institution: Institution) -> dict:
    return {
        "id": institution.id,
        "name": institution.name,
        "provider": institution.provider,
        "status": str(institution.status),
        "domain": institution.domain,
    }


def me_view(user: User, institution: Institution | None) -> dict:
    return {
        "id": user.id,
        "telegram_id": user.telegram_id,
        "locale": user.locale,
        "verified": user.verified,
        "provider": user.provider,
        "original_name": name_view(user.original_name),
        "display_name": name_view(user.display_name),
        "institution": institution_view(institution) if institution is not None else None,
    }


def mailbox_view(mailbox: Mailbox) -> dict:
    return {
        "id": mailbox.id,
        "kind": str(mailbox.kind),
        "status": str(mailbox.status),
        "local_part": mailbox.local_part,
        "domain": mailbox.domain,
        "address": mailbox.address,
    }


def transfer_view(transfer: Transfer, viewer_id: str, names: Mapping[str, str]) -> dict:
    return {
        "id": transfer.id,
        "mailbox_id": transfer.mailbox_id,
        "address": transfer.address,
        "direction": "outgoing" if transfer.to_user_id == viewer_id else "incoming",
        "from_user_name": names.get(transfer.from_user_id, ""),
        "to_user_name": names.get(transfer.to_user_id, ""),
        "message": transfer.message,
        "owner_decision": str(transfer.owner_decision),
        "admin_decision": str(transfer.admin_decision),
        "status": str(transfer.status),
        "created_at": transfer.created_at.isoformat(),
    }


def outbound_view(outbound: OutboundRequest) -> dict:
    return {
        "id": outbound.id,
        "mailbox_id": outbound.mailbox_id,
        "mailbox_address": outbound.mailbox_address,
        "to": outbound.to,
        "subject": outbound.subject,
        "status": str(outbound.status),
        "files": [{"name": f.name, "size": f.size} for f in outbound.files],
        "created_at": outbound.created_at.isoformat(),
    }


def custom_domain_view(domain: CustomDomain, mx_host: str) -> dict:
    return {
        "id": domain.id,
        "domain": domain.domain,
        "scope": str(domain.scope),
        "status": str(domain.status),
        "records": [
            {"type": record.type, "name": record.name, "value": record.value}
            for record in dns_records(domain.domain, domain.token, mx_host=mx_host)
        ],
    }


def forwarding_view(forwarding: Forwarding) -> dict:
    return {
        "email": forwarding.email,
        "status": str(forwarding.status),
        "expires_at": forwarding.expires_at.isoformat() if forwarding.expires_at else None,
    }
