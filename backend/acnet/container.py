"""Composition root: wires repositories, adapters and use cases once for every interface (HTTP, bot, SMTP)."""

from __future__ import annotations

import hashlib
import hmac
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from acnet.application.admins import AdminLogin, ManageRecipients
from acnet.application.context import Deps, Limits, is_admin, is_owner
from acnet.application.domains import AddCustomDomain, CheckCustomDomain, DecideCustomDomain
from acnet.application.forwarding import ForwardInbound, ManageForwarding
from acnet.application.institutions import RejectInstitution, SetInstitutionDomain
from acnet.application.mailboxes import (
    DecideMailbox,
    DecideTransfer,
    DeleteMailbox,
    ReassignMailbox,
    RequestMailbox,
    ResolveRecipient,
    RespondTransfer,
)
from acnet.application.outbound import DecideOutbound, SubmitOutbound
from acnet.application.ports import DnsVerifier, IdentityProvider, MailSender, Notifier, SenderAuthenticator, Translator
from acnet.application.rate_limit import RateLimiter
from acnet.application.users import UpdateProfile, VerifyUser
from acnet.config import BotConfig, Settings
from acnet.infrastructure.background import BackgroundJobs
from acnet.infrastructure.mail.dkim import DkimSenderAuthenticator
from acnet.infrastructure.providers.registry import ProviderSettings, source_host_finder


@dataclass(frozen=True, slots=True)
class Container:
    settings: Settings
    config: BotConfig
    store: Any
    notifier: Notifier
    translator: Translator
    deps: Deps
    providers: Mapping[str, IdentityProvider]
    background: BackgroundJobs  # mail forwarding
    verify_limiter: RateLimiter
    mailbox_limiter: RateLimiter
    outbound_limiter: RateLimiter
    admin_login_limiter: RateLimiter

    verify_user: VerifyUser
    update_profile: UpdateProfile
    request_mailbox: RequestMailbox
    delete_mailbox: DeleteMailbox
    respond_transfer: RespondTransfer
    decide_transfer: DecideTransfer
    decide_mailbox: DecideMailbox
    resolve_recipient: ResolveRecipient
    submit_outbound: SubmitOutbound
    decide_outbound: DecideOutbound
    add_custom_domain: AddCustomDomain
    check_custom_domain: CheckCustomDomain
    decide_custom_domain: DecideCustomDomain
    set_institution_domain: SetInstitutionDomain
    reject_institution: RejectInstitution
    reassign_mailbox: ReassignMailbox
    manage_forwarding: ManageForwarding
    forward_inbound: ForwardInbound
    admin_login: AdminLogin
    manage_recipients: ManageRecipients

    def is_owner(self, telegram_id: int) -> bool:
        return is_owner(self.deps, telegram_id)

    async def is_admin(self, telegram_id: int) -> bool:
        return await is_admin(self.deps, telegram_id)

    async def list_pending(self) -> list[Any]:
        """Everything waiting on an admin decision, as bot PendingItem rows."""
        from acnet.interfaces.bot.admin import PendingItem  # local import: bot package imports this module

        items: list[Any] = []
        for inst in await self.store.institutions.list_pending():
            items.append(PendingItem(entity="inst", object_id=inst.id, title=inst.name))
        for mbx in await self.store.mailboxes.list_pending():
            items.append(PendingItem(entity="mbx", object_id=mbx.id, title=mbx.address or mbx.local_part))
        for trf in await self.store.transfers.list_pending():
            items.append(PendingItem(entity="trf", object_id=trf.id, title=trf.address))
        for out in await self.store.outbound.list_pending():
            items.append(PendingItem(entity="out", object_id=out.id, title=out.subject))
        for dom in await self.store.custom_domains.list_pending():
            items.append(PendingItem(entity="dom", object_id=dom.id, title=dom.domain))
        return items


def build_container(
    settings: Settings,
    config: BotConfig,
    store: Any,
    notifier: Notifier,
    translator: Translator,
    providers: Mapping[str, IdentityProvider],
    mail_sender: MailSender,
    dns_verifier: DnsVerifier,
    sender_verified: SenderAuthenticator | None = None,
) -> Container:
    deps = Deps(
        users=store.users,
        institutions=store.institutions,
        mailboxes=store.mailboxes,
        transfers=store.transfers,
        outbound=store.outbound,
        custom_domains=store.custom_domains,
        forwarding=store.forwarding,
        admin_recipients=store.admin_recipients,
        admin_tokens=store.admin_tokens,
        admin_sessions=store.admin_sessions,
        notifier=notifier,
        translate=translator,
        identity_providers=providers,
        dns=dns_verifier,
        mail=mail_sender,
        sender_verified=sender_verified or DkimSenderAuthenticator(),
        notices=BackgroundJobs(concurrency=2),
        source_host=source_host_finder(
            settings.hemis_base_url_template or ProviderSettings().hemis_base_url_template
        ),
        admin_ids=settings.admin_ids,
        reserved_slugs=frozenset(config.reserved_slugs),
        root_domain=config.brand.root_domain,
        brand_name=config.brand.name,
        brand_short_name=config.brand.short_name,
        admin_url=config.brand.admin_url,
        secret=hmac.new(settings.bot_token.encode(), b"acnet-forwarding", hashlib.sha256).digest(),
        mx_host=config.brand.mx_host,
        languages=frozenset(config.languages),
        default_locale=config.default_language,
        limits=Limits(
            custom_mailboxes_per_user=config.limits.custom_mailboxes_per_user,
            outbound_max_files=config.limits.outbound_max_files,
            outbound_max_bytes=config.limits.outbound_max_bytes,
        ),
    )
    return Container(
        settings=settings,
        config=config,
        store=store,
        notifier=notifier,
        translator=translator,
        deps=deps,
        providers=providers,
        background=BackgroundJobs(max_per_key=10),
        verify_limiter=RateLimiter(limit=5, window_seconds=600),
        mailbox_limiter=RateLimiter(limit=20, window_seconds=3600),
        outbound_limiter=RateLimiter(limit=20, window_seconds=3600),
        admin_login_limiter=RateLimiter(limit=10, window_seconds=600),
        verify_user=VerifyUser(deps),
        update_profile=UpdateProfile(deps),
        request_mailbox=RequestMailbox(deps),
        delete_mailbox=DeleteMailbox(deps),
        respond_transfer=RespondTransfer(deps),
        decide_transfer=DecideTransfer(deps),
        decide_mailbox=DecideMailbox(deps),
        resolve_recipient=ResolveRecipient(deps),
        submit_outbound=SubmitOutbound(deps),
        decide_outbound=DecideOutbound(deps),
        add_custom_domain=AddCustomDomain(deps),
        check_custom_domain=CheckCustomDomain(deps),
        decide_custom_domain=DecideCustomDomain(deps),
        set_institution_domain=SetInstitutionDomain(deps),
        reject_institution=RejectInstitution(deps),
        reassign_mailbox=ReassignMailbox(deps),
        manage_forwarding=ManageForwarding(deps),
        forward_inbound=ForwardInbound(deps),
        admin_login=AdminLogin(deps),
        manage_recipients=ManageRecipients(deps),
    )
