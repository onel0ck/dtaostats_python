"""Subnet ownership changes by lock conviction (dtaostats/ownership.py)."""
import dataclasses
import unittest

import numpy as np

from dtaostats import ownership as O
from dtaostats import simulate
from tests.test_golden import load

UNLOCK, MATURITY = 934_866, 311_622      # finney, block 9728508


class ConvictionTest(unittest.TestCase):
    def test_closed_form_is_the_integral(self):
        """dM = -M/unlock, dC = (M - C)/maturity, stepped block by block."""
        for perpetual in (True, False):
            mass, conv = 1000.0, 200.0
            for _ in range(20_000):
                m2 = mass if perpetual else mass * (1 - 1 / UNLOCK)
                conv += (mass - conv) / MATURITY
                mass = m2
            got = O.conviction(1000.0, 200.0, 0, np.array([20_000]), UNLOCK, MATURITY, perpetual, False)[0]
            self.assertAlmostEqual(got, conv, delta=1e-3)

    def test_owner_counts_in_full(self):
        self.assertEqual(O.conviction(1000.0, 0.0, 0, np.array([50_000]), UNLOCK, MATURITY, True, True)[0], 1000.0)


class LeaderTest(unittest.TestCase):
    # sn74 at block 9728508: the two aggregate locks on the challenger (rao)
    LOCKS = [(b"c" * 32, True, 866_968_174_108_389, 518_732_191_620_178.6, 9_703_892),
             (b"c" * 32, False, 138_109_844_273_644, 90_295_528_468_917.9, 9_721_883)]
    ARGS = dict(eligible=3_654_368e9, registered_at=5_086_205, next_epoch=9_728_673, tempo=360,
                unlock=UNLOCK, maturity=MATURITY)

    def test_sn74_changes_owner_within_a_few_epochs_of_the_runtime(self):
        block, king = O.leader_change(self.LOCKS, b"o" * 32, set(), **self.ARGS)
        self.assertEqual(king, b"c" * 32)
        self.assertLess(abs(block - 9_748_860), 5 * 360)     # the v506 runtime, simulated

    def test_no_change(self):
        young = dict(self.ARGS, registered_at=9_728_508 - 7200)
        self.assertIsNone(O.leader_change(self.LOCKS, b"o" * 32, set(), **young))
        self.assertIsNone(O.leader_change(self.LOCKS, b"o" * 32, {b"c" * 32}, **self.ARGS))
        owner_leads = self.LOCKS + [(b"o" * 32, True, 2_000_000_000_000_000, 0.0, 9_728_000)]
        self.assertIsNone(O.leader_change(owner_leads, b"o" * 32, set(), **self.ARGS))


class ForecastTest(unittest.TestCase):
    def test_withheld_incentive_is_paid_and_sold_after_the_change(self):
        sn = load()[1]
        i = int(np.argmax((sn.miner_burned > 0.99) & sn.emit & (sn.split[:, 4] > 0.1) & ~sn.no_incentive))
        self.assertGreater(sn.miner_burned[i], 0.99)
        takeover = sn.takeover.copy()
        takeover[i] = sn.block + 3600
        changed = dataclasses.replace(sn, takeover=takeover, miner_own=np.ones(sn.n))
        base = dataclasses.replace(sn, miner_own=np.ones(sn.n))
        sell = (simulate.Scenario(root_sell=1.0, miner_sell=1.0),)
        a = simulate.run(base, sell, horizons=(7200,))[0].price[7200]
        b = simulate.run(changed, sell, horizons=(7200,))[0].price[7200]
        self.assertLess(b[i], a[i])
        others = np.arange(sn.n) != i
        np.testing.assert_allclose(b[others], a[others], rtol=1e-3)


if __name__ == "__main__":
    unittest.main()
