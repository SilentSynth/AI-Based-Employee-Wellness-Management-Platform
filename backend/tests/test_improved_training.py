import unittest
from ml.training_weights import training_positive_weights


class WeightTests(unittest.TestCase):
    def test_rare_emotions_receive_bounded_higher_weights(self):
        rows = [{"labels": ["joy"]} for _ in range(99)] + [{"labels": ["fear"]}]
        result = training_positive_weights(rows, ["joy", "fear", "absent"], cap=6)
        self.assertEqual(result["support"], [99, 1, 0])
        self.assertEqual(result["weights"], [1, 6, 1])

    def test_multilabel_records_count_each_label_once(self):
        rows = [{"labels": ["joy", "fear", "fear"]}, {"labels": ["joy"]}]
        self.assertEqual(training_positive_weights(rows, ["joy", "fear"])["support"], [2, 1])

    def test_zero_power_is_unweighted_control(self):
        rows = [{"labels": ["joy"]} for _ in range(9)] + [{"labels": ["fear"]}]
        self.assertEqual(training_positive_weights(rows, ["joy", "fear"], power=0)["weights"], [1, 1])

    def test_no_inputs_are_modified(self):
        rows = [{"labels": ["joy"]}]
        training_positive_weights(rows, ["joy", "fear"])
        self.assertEqual(rows, [{"labels": ["joy"]}])

    def test_invalid_configuration_and_labels_rejected(self):
        for kwargs in [{"cap": 0}, {"cap": float("nan")}, {"power": 2}]:
            with self.assertRaises(ValueError):
                training_positive_weights([{"labels": ["joy"]}], ["joy"], **kwargs)
        with self.assertRaises(ValueError):
            training_positive_weights([{"labels": ["unknown"]}], ["joy"])


if __name__ == "__main__":
    unittest.main()
