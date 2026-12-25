# Model evaluation

> **This is an empty template. The model has not been trained yet.**
> Every number here must come from a run we did ourselves with
> `ml/evaluate.ipynb`. If we don't have a number, we write "not measured".

## The run

| | |
|---|---|
| Date of the training | _not done yet_ |
| Who ran it | |
| Link to the Kaggle notebook version | |
| Starting model | `yolo26s.pt` |
| Ultralytics version | 8.4.255 |
| Epochs asked for / epochs really trained | |
| Photo size | 640 |
| Batch size | |
| Seed of the split | 42 |
| GPU and training time | |

## The data

Copy this table from the output of `ml/merge.py`.

| Split | Photos | Pothole boxes | Crack boxes | Garbage boxes |
|---|---|---|---|---|
| train | | | | |
| val | | | | |
| test | | | | |

| Source | Version or download date | Licence | Photos used |
|---|---|---|---|
| RDD2022 India | | | |
| Roboflow `pothole-detection-irkz9` | | | |
| Roboflow `garbage_detection-wvzwv` | | | |

## Results on the test photos

Paste the table from `per_class.md` here.

| Class | Test boxes | Precision | Recall | mAP50 | mAP50-95 |
|---|---|---|---|---|---|
| pothole | | | | | |
| crack | | | | | |
| garbage | | | | | |
| **all** | | | | | |

Precision and recall in this table are measured at the confidence limit that
gives the best balance between the two. Our server uses a fixed limit
(`CONF_THRESHOLD`, 0.25), so what users see can be a little different.

## Confusion matrix

Save the picture as `docs/confusion_matrix.svg`, then replace this line with
`![Confusion matrix](confusion_matrix.svg)`.

## PyTorch and ONNX give the same boxes?

Paste the output of `ml/compare.py` here.

## Speed and memory

| Where | Time for one photo | Memory | How we measured it |
|---|---|---|---|
| Our laptop | | | |
| Render free tier | | | |

## What the model gets wrong

Look at 20 test photos and write down what you see. Judges like honest answers.

- Missed problems (false negatives):
- Boxes where nothing is wrong (false positives):
- Classes that get mixed up:
- Our own photos, taken with a phone in our city:

## What we would do next

-
