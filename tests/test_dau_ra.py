import csv

import pytest

import dau_ra
from conftest import ROOT

CFG = ROOT / "0_dieu_khien" / "dau_ra.toml"


def write_cfg(tmp_path, body: str):
    p = tmp_path / "cfg.toml"
    p.write_text(body, encoding="utf-8")
    return p


SIMPLE = """
[chung]
gia_tri_trong = "?"
[mo_phong]
tieu_de = "Tiêu đề {requests}"
[mo_phong.cong_thuc]
gap_doi = "X * 2"
[[mo_phong.cot]]
ten = "A"
bieu_thuc = "gap_doi"
don_vi = "đv"
dinh_dang = ".1f"
[[mo_phong.cot]]
ten = "Ẩn"
bieu_thuc = "X"
bat = false
[[mo_phong.cot]]
ten = "B"
bieu_thuc = "Y / 0"
dinh_dang = ".1f"
"""


def test_default_config_valid():
    assert dau_ra.main(["--kiem-tra"]) == 0


def test_formula_rename_and_unit(tmp_path):
    bang = dau_ra.BangKetQua("mo_phong", write_cfg(tmp_path, SIMPLE))
    assert bang.them(dict(X=1.5, Y=1)).startswith("A 3.0 đv")


def test_hidden_column_not_printed(tmp_path):
    bang = dau_ra.BangKetQua("mo_phong", write_cfg(tmp_path, SIMPLE))
    assert "Ẩn" not in bang.them(dict(X=1.0, Y=1))


def test_error_value_shows_placeholder(tmp_path):
    bang = dau_ra.BangKetQua("mo_phong", write_cfg(tmp_path, SIMPLE))
    assert bang.them(dict(X=1.0, Y=1)).endswith("B ?")


def test_title_template(tmp_path):
    bang = dau_ra.BangKetQua("mo_phong", write_cfg(tmp_path, SIMPLE))
    assert bang.tieu_de_text(dict(requests=10000)) == "Tiêu đề 10000"


def test_unknown_variable_explained(tmp_path):
    bang = dau_ra.BangKetQua("mo_phong", write_cfg(tmp_path, SIMPLE.replace('"gap_doi"', '"khong_co"')))
    with pytest.raises(dau_ra.CauHinhLoi, match="Biến có sẵn"):
        bang.them(dict(X=1.0, Y=1))


def test_unsafe_expression_rejected(tmp_path):
    with pytest.raises(dau_ra.CauHinhLoi):
        dau_ra.BangKetQua("mo_phong", write_cfg(tmp_path, SIMPLE.replace('"X * 2"', '"__import__(\'os\')"')))


def test_theory_function_in_formula():
    v = dau_ra.tinh(dau_ra.bien_dich("R_ly_thuyet(1, 0.001, 500, 0.02)", "t"), {}, "t")
    assert v == pytest.approx(0.022)


def test_csv_written(tmp_path):
    bang = dau_ra.BangKetQua("mo_phong", write_cfg(tmp_path, SIMPLE))
    bang.them(dict(X=2.0, Y=1))
    rows = list(csv.DictReader(open(bang.ghi_csv(tmp_path / "out.csv"), encoding="utf-8-sig")))
    assert rows[0]["A (đv)"] == "4.0"


def test_run_compare_uses_config(tmp_path):
    import asyncio

    import run_compare
    cfg = write_cfg(tmp_path, SIMPLE.replace('tieu_de = "Tiêu đề {requests}"', 'tieu_de = "TD"')
                    .replace('"Y / 0"', '"R_lt * 1000 if R_lt else None"'))
    args = run_compare.parse_args(["--requests", "200", "--reps", "1", "--rho", "0.5", "--cau-hinh", str(cfg)])
    lines = asyncio.run(run_compare.main(args))
    assert len(lines) == 3 and all(line.startswith("A ") for line in lines)
