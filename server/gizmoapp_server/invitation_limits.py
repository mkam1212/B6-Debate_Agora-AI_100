"""Lifetime invitation slots shared by email delivery and referral redemption."""
import time

INVITE_LIMIT = 5


def claim_slot(connection, inviter_id, email):
    """Caller holds BEGIN IMMEDIATE, so mail batches and signups cannot race."""
    user = connection.execute('SELECT suspended,invites_disabled FROM account_users WHERE id=?', (inviter_id,)).fetchone()
    if not user or user['suspended'] or user['invites_disabled']:
        return False
    if connection.execute('SELECT 1 FROM account_invite_slots WHERE inviter_id=? AND email=?', (inviter_id, email)).fetchone():
        return True
    used = connection.execute('SELECT COUNT(*) FROM account_invite_slots WHERE inviter_id=?', (inviter_id,)).fetchone()[0]
    if used >= INVITE_LIMIT:
        return False
    connection.execute('INSERT INTO account_invite_slots VALUES (?,?,?)', (inviter_id, email.casefold(), int(time.time())))
    return True


def remaining_slots(connection, user_id):
    used = connection.execute('SELECT COUNT(*) FROM account_invite_slots WHERE inviter_id=?', (user_id,)).fetchone()[0]
    return max(0, INVITE_LIMIT - used)
