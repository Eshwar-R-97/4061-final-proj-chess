import csv
import json
import os
from pathlib import Path

import numpy as np
import pytest
import torch
from PIL import Image

from chessvision.contract import NUM_CLASSES, RecognitionResult, placement_to_classes
from chessvision.vision.crops import read_crops, square_box, write_crops
from chessvision.vision.model import ChessResNeXt, checkpoint_path, clean_state_dict
from chessvision.vision.preprocess import MEAN, STD, centre_square, load_upright, to_tensor, to_uint8

HAVE_CKPT = os.path.exists(checkpoint_path())
needs_ckpt = pytest.mark.skipif(not HAVE_CKPT, reason="checkpoint not downloaded (scripts.download_weights)")
SAMPLE = [r for r in csv.DictReader(open("data/sample/labels.csv")) if os.path.exists(r["image"])]
needs_sample = pytest.mark.skipif(not SAMPLE, reason="sample images not fetched (scripts.fetch_chessred_sample)")


def test_model_shape_and_keys():
    m = ChessResNeXt()
    keys = list(m.state_dict())
    assert keys[0] == "feature_extractor.0.weight" and keys[-1] == "classifier.bias"
    assert m.classifier.out_features == 64 * NUM_CLASSES


def test_clean_state_dict_strips_prefix():
    sd = {"model.feature_extractor.0.weight": 1, "classifier.bias": 2, "other": 3}
    assert clean_state_dict(sd) == {"feature_extractor.0.weight": 1, "classifier.bias": 2}


def test_wrap_and_plain():
    px = np.array([[[0, 1, 2], [128, 254, 255]]], dtype=np.uint8)
    plain = to_tensor(px, "plain")[0].permute(1, 2, 0).numpy() * STD + MEAN
    wrap = to_tensor(px, "wrap")[0].permute(1, 2, 0).numpy() * STD + MEAN
    assert np.allclose(plain * 255, px, atol=1e-3)
    # (255 x) mod 256 == (256 - x) mod 256, i.e. a near-negative image
    assert np.allclose(wrap * 255, [[[0, 255, 254], [128, 2, 1]]], atol=1e-3)
    # same as torch's own float -> uint8 cast that the authors' ToPILImage relied on
    t = torch.arange(256).float().mul(255).byte()
    assert t.tolist() == [(255 * x) % 256 for x in range(256)]
    with pytest.raises(ValueError):
        to_tensor(px, "bogus")


def test_crop_and_exif(tmp_path):
    # a 400x300 landscape photo stored with EXIF "rotate 90" becomes 300x400 portrait
    img = Image.new("RGB", (400, 300), (10, 20, 30))
    exif = Image.Exif()
    exif[0x0112] = 6
    p = tmp_path / "a.jpg"
    img.save(p, exif=exif)
    up = load_upright(str(p))
    assert up.size == (300, 400)
    assert centre_square(300, 400) == [0, 50, 300, 350]
    pix, box = to_uint8(up)
    assert pix.shape == (1024, 1024, 3) and pix.dtype == np.uint8 and box == [0, 50, 300, 350]
    with pytest.raises(ValueError):
        to_uint8(up, [0, 0, 500, 500])


def test_crops_csv(tmp_path):
    assert square_box(100, 100, 300, 260, 1000, 800, margin=0) == [100, 80, 300, 280]
    assert square_box(0, 0, 900, 900, 1000, 800, margin=0.1) == [50, 0, 850, 800]  # clipped to fit
    f = tmp_path / "crops.csv"
    write_crops({("low", "P01"): [1, 2, 3, 4]}, str(f))
    assert read_crops(str(f)) == {("low", "P01"): [1, 2, 3, 4]}


@needs_ckpt
@needs_sample
def test_recognize_sample_image():
    from chessvision.vision import recognize

    row = SAMPLE[0]
    r = recognize(row["image"])
    assert isinstance(r, RecognitionResult) and r.input_mode == "wrap"
    assert len(r.probs) == 64 and all(abs(sum(p) - 1) < 1e-6 for p in r.probs)
    assert r.crop_box == [0, 0, 3072, 3072] and r.image == row["image"]
    pred = placement_to_classes(r.placement)
    truth = placement_to_classes(row["placement"])
    # verifies square order and input mode: the paper's model gets ~94% of squares right
    assert sum(a == b for a, b in zip(pred, truth)) >= 56
    assert RecognitionResult.from_json(r.to_json()).placement == r.placement
    assert json.loads(r.to_json())["schema"] == "recognition/v1"
