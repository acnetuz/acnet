# Administration

There are two kinds of administrators:

- **Owners** are the Telegram user ids listed in `ADMIN_IDS`. Only owners can use `/admin` and the admin website.
- **Recipients** are extra Telegram user ids that owners add in the admin website. They receive the same notifications and can accept or decline them in Telegram.

Both receive all moderation requests in their chat with the bot. Every decision triggers a Telegram notification to the requester.

Administrators do not see passwords. Verification credentials are never sent to the admin chat.

## 1. Institution requests

When the first user of an unknown institution is verified, the institution is created with status `pending`. The admin chat receives a message with the institution name, the provider and an inline button **Set domain**.

1. Press **Set domain**.
2. Reply with a slug. Rules: `^[a-z0-9-]{2,40}$`, unique, not reserved (`www`, `app`, `api`, `mx`, `mail`, `admin`, and the others listed in `reserved_slugs` in `config/botconfig.json`).
3. The institution becomes `active` with the domain `<slug>.acnet.uz`. Users of the institution are notified.

To reject an institution, press **Reject**. Users are notified of the rejection.

## 2. Personal mailbox changes

- A personal mailbox whose display name matches the original name is approved automatically. If the institution is still pending, the mailbox waits in `pending_domain` and is activated when the domain is confirmed.
- A personal mailbox whose display name has changed arrives as `pending_admin`. Press **Approve** or **Deny**.

## 3. Custom mailboxes

A request for a free local part (for example `counselor@200maktab.acnet.uz`) arrives as `pending_admin`. Check the institution and the requester, then press **Approve** or **Deny**. A denial notifies the requester.

## 4. Transfers

A transfer needs two decisions:

1. The previous owner accepts or declines in the mini app.
2. The administrator approves or denies in the admin chat.

The transfer moves the mailbox only when both agree. The admin message includes the optional note from the requester. Any denial notifies the requester.

## 5. Outbound mail

Users send mail from the mini app. The files are relayed to the admin chat as Telegram documents and stored only as `file_id`s. The admin message shows the sender mailbox, the recipient, the subject and the body.

- **Approve**: the backend fetches each file through the Bot API and sends the letter directly to the recipient's MX with DKIM.
- **Deny**: the sender is notified.

Read the content before approving. Deny messages that are spam, harassing, or that break the acceptable use rules in the Terms of Service.

If delivery fails, the status becomes `failed` and the sender is notified.

## 6. Custom domains

For a domain that has passed DNS verification (status `pending_admin`), the admin chat shows the domain, the scope (institution or personal) and the requester. **Approve** sets the domain to `active`. **Reject** sets it to `rejected`.

## 7. Acceptable use

Refuse or deny requests that:

- create mailboxes for people who do not belong to the institution;
- impersonate officials, teachers or other people;
- send spam, phishing or malware;
- hide the identity of the sender.

Record the reason in the notification text if your team has a template for it.

## 8. Privacy during moderation

- Do not forward outbound letters or attachments outside the admin team.
- Do not copy personal data from requests into other chats or documents.
- Requests are retained only as long as the platform needs them. Follow the retention text in `legal/privacy.<lang>.md`.

## 9. Admin website

1. Send `/admin` to the bot in a private chat.
2. Open the link from the reply. It works once and expires after 5 minutes. Do not forward it.
3. You stay signed in for 12 hours, or until you sign out.

The website at `https://admin.acnet.uz` lists institutions, mailboxes, transfers, outbound letters, custom domains and users. You can accept or reject schools there (set the slug to accept) and decide every other request.

### Moving a mailbox to another account

In the mailbox list, choose the mailbox, choose to reassign it and enter the Telegram id of the new owner (find it in the user list). The new owner must be verified and belong to the same institution. Open transfers of that mailbox are denied, and both users are notified.

### Notification recipients

Owners add a recipient by Telegram id, with an optional label. The person must have started the bot first: a test message is sent, and the id is refused if the bot cannot reach it. Removing a recipient revokes access immediately, including the buttons in messages already sent. Owners cannot be removed here. A recipient sees moderation requests with personal data, so add only people you trust.

## 10. Admin list

Changes to `ADMIN_IDS` take effect after the backend restarts:

```bash
cd deploy && docker compose restart backend
```
