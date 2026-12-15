"""Subnet ownership changes by lock conviction (staking/lock.rs::change_subnet_owner_if_needed).

At every epoch of a subnet older than a year, the hotkey with the highest conviction takes
the subnet if its conviction exceeds 18 % of the eligible alpha and it belongs to another
coldkey. Locks mature with time, so a forecast can contain such a change. It matters for the
yield when the owner's hotkey earns the miner incentive: that incentive is withheld
(MinerBurned) only while the hotkey belongs to the owner, and is paid out afterwards.

The locks are taken as they are now: no new locks, no unlocks; eligible alpha held constant.
"""
from __future__ import annotations

import numpy as np

ONE_YEAR = 7200 * 365 + 1800        # blocks
THRESHOLD = 0.18                    # of the eligible alpha
LOOK_AHEAD = 90 * 7200              # blocks searched for a change


def conviction(mass, conv, updated, t, unlock, maturity, perpetual: bool, owner: bool):
    """Conviction of one aggregate lock rolled forward to the blocks ``t`` (array)
    (lock.rs::calculate_decayed_mass_and_conviction)."""
    dt = np.maximum(np.asarray(t, dtype=float) - updated, 0.0)
    decay = lambda tau: np.exp(-np.minimum(dt / tau, 40.0)) if tau else (dt == 0).astype(float)
    ripe, left = decay(maturity), decay(unlock)
    mass_t = np.full_like(dt, mass) if perpetual else mass * left
    if owner:                       # the owner's locks count in full at once
        return mass_t
    if perpetual:
        gained = mass * (1.0 - ripe)
    elif not unlock or not maturity:
        gained = 0.0 * dt
    elif unlock == maturity:
        gained = mass * dt / maturity * ripe
    else:
        gained = mass * np.maximum(unlock * (left - ripe) / (unlock - maturity), 0.0)
    return conv * ripe + gained


def leader_change(locks, owner_hotkey, owned_by_owner, eligible, registered_at,
                  next_epoch, tempo, unlock, maturity):
    """(epoch block, hotkey) of the next change of owner, or None.

    ``locks``: [(hotkey, perpetual, mass, conviction, last update)] of the subnet, in rao;
    ``owned_by_owner``: hotkeys among them that belong to the present owner's coldkey."""
    if not locks or eligible <= 0 or tempo <= 0:
        return None
    t = next_epoch + tempo * np.arange(LOOK_AHEAD // tempo + 1)
    hotkeys = sorted({lock[0] for lock in locks})
    score = np.zeros((len(hotkeys), len(t)))
    for hk, perpetual, mass, conv, updated in locks:
        score[hotkeys.index(hk)] += conviction(mass, conv, updated, t, unlock, maturity,
                                               perpetual, hk == owner_hotkey)
    king = score.argmax(axis=0)
    foreign = np.array([hk != owner_hotkey and hk not in owned_by_owner for hk in hotkeys])
    hit = foreign[king] & (score.max(axis=0) > THRESHOLD * eligible) & (t >= registered_at + ONE_YEAR)
    if not hit.any():
        return None
    i = int(hit.argmax())
    return int(t[i]), hotkeys[int(king[i])]
