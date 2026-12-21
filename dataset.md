# Dataset notes and licensing

## What the shipped model was trained on

The shipped model (`models/artifacts/pcb_model.joblib`) was trained on **60 synthetic boards**
(6 images each: one per class, 360 images) produced by `models/synthetic_data.py`.
These are drawings, not photographs. Consequences:

* Metrics in `models/artifacts/metrics.json` only describe how well the classifier separates
  these drawn defect styles on 15 held-out synthetic boards. They say nothing about real PCBs.
* The model is flagged `is_demo` in its metadata, and every results page, report and
  dashboard shows a "Demo model" warning.
* Licensing: the generator code and the images it produces are part of this project.
  No third-party images are included.

## Using a real dataset

No real PCB dataset is bundled, because redistribution terms differ per dataset and must be
checked by the person publishing the repository. Public PCB defect datasets exist (for example
PKU-Market-PCB and DeepPCB, as well as various sets on Kaggle and Roboflow Universe). This project
has **not** verified their licences or whether their defect classes match this project's six
categories. Before using one:

1. Read its licence and citation requirements. Many are research/non-commercial only.
2. Compare its class list with `CLASSES` in `config.py`. Bare-board datasets typically label
   fabrication defects (open circuit, short, mouse bite, spur, spurious copper), not assembly
   defects such as missing components or misalignment. Either edit `CLASSES`,
   `CLASS_LABELS` and `SEVERITY_BY_CLASS` to match the data, or choose an assembly-inspection dataset.
3. Arrange the images as described in `dataset/README.md`, with a board ID prefix.
4. Train: `python -m models.train_model --data dataset/train_data --name "<dataset name>"`.
   The model is then recorded as non-demo and the demo warning is dropped. Review the
   metrics and confusion matrix before trusting it.

## Leakage prevention

* Split is by board ID (`GroupShuffleSplit`), asserted in code and covered by a test.
* Augmentation (flips, brightness/contrast, noise) is applied to training images only, after the split.
* Probability calibration uses group-aware cross-validation inside the training set.
* If filenames lack a board ID, the trainer warns that near-duplicate leakage cannot be excluded.

## Object detection

This project classifies whole images. It does not output defect bounding boxes, because that
needs a dataset with box annotations (e.g. YOLO or Pascal VOC format) and a detector such as
YOLO or Faster R-CNN (PyTorch/TensorFlow). The yellow boxes shown in the app come from classical
OpenCV processing and are labelled "unvalidated".
