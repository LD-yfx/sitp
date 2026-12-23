import unittest

import numpy as np
from metrics import align, future, measure, reference, rotation


class TestScoring(unittest.TestCase):
    def test_skip_gaps_and_boundaries(self):
        gt = np.array([[0, 1, 2], [0.1, 2, 3], [1, 5, 6]])
        xy = reference(np.array([-0.1, 0.05, 0.1, 0.4, 1, 2]), gt, 0.1)
        self.assertTrue(np.isnan(xy[[0, 3, 5]]).all())
        np.testing.assert_allclose(xy[[1, 2, 4]], [[1.5, 2.5], [2, 3], [5, 6]])

    def test_train_only_alignment_and_lever(self):
        th = np.linspace(0, 5, 100)
        poses = np.tile(np.eye(4)[:3], (len(th), 1, 1))
        for i, x in enumerate(th):
            poses[i, :2, :2] = rotation(x)
            poses[i, :2, 3] = [x, np.sin(2 * x)]
        target = poses[:, :2, 3] + poses[:, :2, :2] @ [0.15, -0.02]
        gt = target @ rotation(0.4).T + [2.0, -1.0]
        mask = th < 2
        perturbed = gt.copy()
        perturbed[~mask] += 100
        pred, p = align(poses, perturbed, mask)
        np.testing.assert_allclose(pred, gt, atol=1e-6)
        np.testing.assert_allclose(p["lever_m"], [0.15, -0.02, 0.0], atol=1e-6)

    def test_future_no_wrap_and_translation_cancellation(self):
        t = np.arange(40) / 10
        gt = np.column_stack((t, t * 0))
        err, dep = future(t, gt + [1, 0], gt, 2)
        np.testing.assert_allclose(err[:20], 1)
        np.testing.assert_allclose(dep[:20], 0, atol=1e-10)
        self.assertTrue(np.isnan(dep[20:]).all())

    def test_scores_do_not_filter_on_future_quality(self):
        t = np.arange(200) / 10
        g = np.column_stack((t, t * 0))
        q = np.tile((1 - t / 20)[:, None], (1, 3))
        controls = np.column_stack((np.sin(t), np.cos(t), t))
        valid = t < 17
        report, _ = measure(
            t, g + np.column_stack((t**2, t * 0)), g, q, valid, t >= 6, controls, False
        )
        target = report["targets"]["displacement_2s"]
        self.assertEqual(target["n"], 110)
        self.assertAlmostEqual(target["rho"]["q_fused"], -1)


if __name__ == "__main__":
    unittest.main()
