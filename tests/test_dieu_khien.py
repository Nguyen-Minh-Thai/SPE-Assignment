"""Kiểm thử bảng điều khiển chay.py, tinh_toan.py và các mục [runtime]/[tham_so]/[may] của dau_ra.toml."""
import sys
from pathlib import Path

import pytest

from conftest import ROOT

sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "3_tinh_toan"))
import chay  # noqa: E402
import tinh_toan  # noqa: E402
from dau_ra import CauHinhLoi, doc_may, doc_runtime, doc_tham_so  # noqa: E402

TOML = (ROOT / "0_dieu_khien" / "dau_ra.toml").read_text(encoding="utf-8")


def cfg(tmp_path, them="", thay=None):
    s = TOML if thay is None else TOML.replace(*thay)
    p = tmp_path / "c.toml"
    p.write_text(s + them, encoding="utf-8")
    return p


def test_so_sanh_lay_file_moi_nhat_cua_phan_khong_chay(tmp_path):
    import json, os
    def f(ten, phan, t, rt="x"):
        p = tmp_path / ten
        p.write_text(json.dumps({"phan": phan, "hang": [{"runtime": rt}]}), encoding="utf-8")
        os.utime(p, (t, t))
        return p
    cu_tt, moi_tt = f("a.bien.json", "tinh_toan", 100), f("b.bien.json", "tinh_toan", 200)
    f("c.bien.json", "mo_phong", 150)
    dt_n, dt_b = f("d.bien.json", "do_that", 120, "node"), f("e.bien.json", "do_that", 130, "bun")
    moi_mp = f("g.bien.json", "mo_phong", 1000)
    kq = set(chay.chon_file_so_sanh(tmp_path, 900))
    assert kq == {moi_tt, dt_n, dt_b, moi_mp} and cu_tt not in kq


def test_runtime_tat_bang_bat_false(tmp_path):
    p = cfg(tmp_path, thay=("ten = \"Bun 1.2\"\nbat = true", "ten = \"Bun 1.2\"\nbat = false"))
    assert "bun" not in doc_runtime(p) and "bun" in doc_runtime(p, ca_tat=True)


def test_runtime_doi_ten_hien_trong_tinh_toan(tmp_path, capsys):
    p = cfg(tmp_path, thay=('ten = "Node.js 22"', 'ten = "NODE-THU"'))
    assert tinh_toan.main(["--runtime", "node", "--cau-hinh", str(p)]) == 0
    assert "NODE-THU" in capsys.readouterr().out


def test_runtime_cpu_sai_bao_loi(tmp_path):
    with pytest.raises(CauHinhLoi):
        doc_runtime(cfg(tmp_path, thay=("cpu = 8", "cpu = 0")))


def test_tham_so_vuot_10000_bao_loi(tmp_path):
    with pytest.raises(CauHinhLoi):
        doc_tham_so(cfg(tmp_path, thay=("requests = 10000", "requests = 20000")))



def test_tinh_toan_khop_cong_thuc():
    v = tinh_toan.bien_dong("x", 1, 0.001, 0.02, rho=0.5)
    assert v["R_lt"] == pytest.approx(0.022) and v["X_max"] == pytest.approx(1000)


def test_tinh_toan_tai_dong_khong_co_R():
    v = tinh_toan.bien_dong("x", 8, 0.001, 0.02, N=100)
    assert v["R_lt"] is None and v["X_max"] == pytest.approx(100 / 0.021)


def test_chay_chi_mot_phan_mot_mo_hinh():
    goi = []
    assert chay.chay(["tinh-toan"], ["bun"], run=lambda c: goi.append(c) or 0) == 0
    assert len(goi) == 1 and "tinh_toan.py" in goi[0][1] and "bun" in goi[0] and "node" not in goi[0]


def test_chay_all_dung_thu_tu_va_do_that_tung_mo_hinh():
    goi = []
    chay.chay(list(chay.PHAN), ["node", "loom"], run=lambda c: goi.append(Path(c[1]).name) or 0)
    assert goi == ["tinh_toan.py", "run_compare.py", "run_bench.py", "run_bench.py"]


def test_menu_va_bao_loi_lenh_con():
    tra_loi = iter(["2", "node bun"])
    assert chay.menu(lambda _: next(tra_loi)) == (["mo-phong"], ["node", "bun"])
    assert chay.chay(["mo-phong"], None, run=lambda c: 3) == 1


# ---------------- ảnh ----------------
from dau_ra import BangKetQua, MAU, ten_khong_trung  # noqa: E402


def test_ten_trung_danh_so_2_3(tmp_path):
    (tmp_path / "a.png").write_bytes(b"x")
    assert ten_khong_trung(tmp_path / "a.png").name == "a_2.png"
    (tmp_path / "a_2.png").write_bytes(b"x")
    assert ten_khong_trung(tmp_path / "a.png").name == "a_3.png"



def test_ve_anh_mac_dinh_moi_phan(tmp_path):
    pytest.importorskip("matplotlib")
    for phan in ("tinh_toan", "mo_phong", "do_that"):
        b = BangKetQua(phan)
        b.them(MAU[phan])
        assert all(p.exists() and p.stat().st_size > 1000 for p in b.ve_anh(tmp_path))
    assert len(list(tmp_path.glob("*.png"))) == 5


def test_ve_lai_khong_ghi_de(tmp_path):
    pytest.importorskip("matplotlib")
    b = BangKetQua("do_that")
    b.them(MAU["do_that"])
    b.ve_anh(tmp_path)
    b.ve_anh(tmp_path)
    assert sorted(p.name for p in tmp_path.iterdir()) == ["do_that_do_tre.png", "do_that_do_tre_2.png"]


def test_tat_anh_bang_bat_false(tmp_path):
    p = cfg(tmp_path, thay=('ten_file = "do_that_do_tre.png"', 'ten_file = "do_that_do_tre.png"\nbat = false'))
    assert BangKetQua("do_that", p).anh == []


def test_them_anh_moi_va_doi_chu(tmp_path):
    p = cfg(tmp_path, '\n[[do_that.anh]]\nten_file = "moi.png"\ntieu_de = "Tiêu đề mới"\ny = "X"\n')
    b = BangKetQua("do_that", p)
    assert [a["ten_file"] for a in b.anh][-1] == "moi.png" and b.anh[-1]["tieu_de"] == "Tiêu đề mới"


def test_anh_loai_sai_bao_loi(tmp_path):
    with pytest.raises(CauHinhLoi):
        BangKetQua("do_that", cfg(tmp_path, '\n[[do_that.anh]]\nten_file = "x.png"\nloai = "tron"\ny = "X"\n'))


def test_anh_bien_khong_co_bao_loi(tmp_path):
    b = BangKetQua("do_that", cfg(tmp_path, '\n[[do_that.anh]]\nten_file = "x.png"\ny = "khong_co"\n'))
    b.them(MAU["do_that"])
    with pytest.raises(CauHinhLoi):
        b.du_lieu_anh(b.anh[-1])


def test_do_that_ve_1_anh_gop_ca_3_mo_hinh(tmp_path, monkeypatch):
    import json, os
    from dau_ra import MAU
    goi = []
    chay.chay(["do-that"], ["node", "bun"], run=lambda c: goi.append(c) or 0, dry_run=True)
    assert all(str(chay.THU_MUC_ANH) not in c for c in goi)          # đo thật không tự vẽ ảnh riêng
    monkeypatch.setattr(chay, "THU_MUC_ANH", tmp_path / "anh")
    for i, rt in enumerate(["Node.js 22", "Bun 1.2", "Java Spring Loom 8"]):
        f = tmp_path / f"{i}.bien.json"
        f.write_text(json.dumps({"phan": "do_that", "hang": [{**MAU["do_that"], "runtime": rt, "p99": 10.0 + i}]}), encoding="utf-8")
    cu = tmp_path / "cu.bien.json"
    cu.write_text(json.dumps({"phan": "do_that", "hang": [{**MAU["do_that"], "runtime": "CU"}]}), encoding="utf-8")
    os.utime(cu, (1, 1))
    anh = chay.ve_anh_do_that(tmp_path, 100, chay.CONFIG)
    assert [p.name for p in anh] == ["do_that_do_tre.png"]          # 1 ảnh, không phải 3


# ---------------- so sánh 3 mô hình (req/s) ----------------
import json  # noqa: E402

from dau_ra import BangKetQua, doc_so_sanh, so_sanh  # noqa: E402


def _bien(tmp_path, phan, hang, ten):
    p = tmp_path / f"{ten}.bien.json"
    p.write_text(json.dumps(dict(phan=phan, hang=hang)), encoding="utf-8")
    return p


def test_ghi_csv_kem_file_bien(tmp_path):
    b = BangKetQua("tinh_toan")
    b.them(tinh_toan.bien_dong("Bun 1.2", 1, 0.001, 0.02, rho=0.5))
    b.ghi_csv(tmp_path / "t.csv")
    d = json.loads((tmp_path / "t.bien.json").read_text(encoding="utf-8"))
    assert d["phan"] == "tinh_toan" and d["hang"][0]["X_max"] == pytest.approx(1000)


def test_so_sanh_gom_3_phan_3_mo_hinh(tmp_path):
    f = [_bien(tmp_path, "tinh_toan", [dict(runtime=r, X_max=x) for r, x in (("Node", 1000), ("Bun", 1000), ("Loom", 8000))], "a"),
         _bien(tmp_path, "mo_phong", [dict(runtime="Node", X=500), dict(runtime="Node", X=850), dict(runtime="Loom", X=6800)], "b"),
         _bien(tmp_path, "do_that", [dict(runtime="Bun", X=298.0)], "c")]
    p = so_sanh(f, tmp_path / "kq", ve=False)[0]
    dong = p.read_text(encoding="utf-8-sig").splitlines()
    assert dong[0] == "runtime,X_max lý thuyết,X mô phỏng,X đo thật"
    assert "Node,1000,850," in dong and "Bun,1000,,298.0" in dong and "Loom,8000,6800," in dong


def test_so_sanh_ve_anh_vao_thu_muc_anh_va_danh_so(tmp_path):
    f = [_bien(tmp_path, "do_that", [dict(runtime="Node", X=297.0), dict(runtime="Bun", X=298.0)], "c")]
    a = so_sanh(f, tmp_path, thu_muc_anh=tmp_path / "anh")
    b = so_sanh(f, tmp_path, thu_muc_anh=tmp_path / "anh")
    assert a[1].name == "so_sanh_req_s.png" and b[1].name == "so_sanh_req_s_2.png" and b[0].name == "so_sanh_req_s_2.csv"


def test_so_sanh_tat_va_doi_cong_thuc(tmp_path):
    p = cfg(tmp_path, thay=('[so_sanh]\nbat = true', '[so_sanh]\nbat = false'))
    f = [_bien(tmp_path, "do_that", [dict(runtime="Node", X=10.0)], "c")]
    assert so_sanh(f, tmp_path, p) == []
    p2 = cfg(tmp_path, thay=('y = "X_max"\ngop = "max"', 'y = "X_max / 1000"\ngop = "min"'))
    assert doc_so_sanh(p2)["nguon"][0]["gop"] == "min"


def test_so_sanh_phan_sai_bao_loi(tmp_path):
    with pytest.raises(CauHinhLoi):
        doc_so_sanh(cfg(tmp_path, thay=('phan = "tinh_toan"\nnhan', 'phan = "abc"\nnhan')))
