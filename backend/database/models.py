"""
Model SQLAlchemy 2.0 untuk CVision AI — mengikuti 26 tabel ERD Original tim:
 1. pengguna                     14. nilai_evaluasi
 2. log_aktivitas                15. hasil_ekstraksi_cv
 3. persetujuan_data             16. riwayat_pendidikan_cv
 4. permintaan_penghapusan_akun  17. riwayat_pengalaman_cv
 5. profil_pelamar               18. keterampilan
 6. preferensi_pelamar           19. ekstraksi_keterampilan (M:N)
 7. detail_preferensi            20. lowongan_keterampilan (M:N)
 8. dokumen_cv                   21. perusahaan
 9. proses_cv                    22. sumber_api_lowongan
10. tahap_proses_cv              23. riwayat_sinkronisasi
11. versi_rubrik                 24. lowongan
12. kriteria_evaluasi            25. hasil_pencocokan
13. hasil_evaluasi               26. detail_rekomendasi
+ 2 tabel fitur PRD: template_cv, perusahaan_favorit
"""

import uuid
from datetime import datetime, timezone
from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, relationship


def _uuid() -> str:
    return str(uuid.uuid4())


def _now() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    pass


# 1. pengguna
class Pengguna(Base):
    __tablename__ = "pengguna"
    id_pengguna = Column(String(36), primary_key=True, default=_uuid)
    nama_lengkap = Column(String(120), nullable=False)
    email = Column(String(255), unique=True, nullable=False, index=True)
    kata_sandi_hash = Column(Text, nullable=False)
    peran = Column(String(20), nullable=False, default="pelamar")  # pelamar | admin | super_admin
    status_akun = Column(String(20), nullable=False, default="aktif")  # aktif | nonaktif
    tanggal_daftar = Column(DateTime(timezone=True), default=_now, nullable=False)
    diperbarui_pada = Column(DateTime(timezone=True), default=_now, onupdate=_now, nullable=False)

    profil = relationship("ProfilPelamar", back_populates="pengguna", uselist=False, cascade="all, delete-orphan")
    preferensi = relationship("PreferensiPelamar", back_populates="pengguna", uselist=False, cascade="all, delete-orphan")
    dokumen_cvs = relationship("DokumenCV", back_populates="pengguna", cascade="all, delete-orphan")
    persetujuans = relationship("PersetujuanData", back_populates="pengguna", cascade="all, delete-orphan")
    logs = relationship("LogAktivitas", back_populates="pengguna", cascade="all, delete-orphan")
    favorit = relationship("PerusahaanFavorit", back_populates="pengguna", cascade="all, delete-orphan")


# 2. log_aktivitas
class LogAktivitas(Base):
    __tablename__ = "log_aktivitas"
    id_log_aktivitas = Column(String(36), primary_key=True, default=_uuid)
    id_pengguna = Column(String(36), ForeignKey("pengguna.id_pengguna", ondelete="CASCADE"), nullable=False, index=True)
    jenis_aktivitas = Column(String(80), nullable=False)
    jenis_entitas = Column(String(80), nullable=False, default="sistem")
    id_entitas = Column(String(64), nullable=True)
    nilai_sebelum = Column(Text, nullable=True)
    nilai_sesudah = Column(Text, nullable=True)
    alamat_ip = Column(String(64), nullable=True)
    keterangan = Column(Text, nullable=True)
    waktu_aktivitas = Column(DateTime(timezone=True), default=_now, nullable=False, index=True)

    pengguna = relationship("Pengguna", back_populates="logs")


# 3. persetujuan_data
class PersetujuanData(Base):
    __tablename__ = "persetujuan_data"
    id_persetujuan = Column(String(36), primary_key=True, default=_uuid)
    id_pengguna = Column(String(36), ForeignKey("pengguna.id_pengguna", ondelete="CASCADE"), nullable=False, index=True)
    jenis_persetujuan = Column(String(80), nullable=False)  # pemrosesan_ai | kebijakan_privasi
    versi_kebijakan = Column(String(30), nullable=False, default="1.0")
    status_persetujuan = Column(String(20), nullable=False, default="disetujui")  # disetujui | dicabut
    tanggal_persetujuan = Column(DateTime(timezone=True), default=_now, nullable=False)
    tanggal_pencabutan = Column(DateTime(timezone=True), nullable=True)

    pengguna = relationship("Pengguna", back_populates="persetujuans")


# 4. permintaan_penghapusan_akun
class PermintaanPenghapusanAkun(Base):
    __tablename__ = "permintaan_penghapusan_akun"
    id_permintaan_penghapusan = Column(String(36), primary_key=True, default=_uuid)
    id_pengguna = Column(String(36), ForeignKey("pengguna.id_pengguna", ondelete="SET NULL"), nullable=True)
    diproses_oleh = Column(String(36), ForeignKey("pengguna.id_pengguna", ondelete="SET NULL"), nullable=True)
    alasan_penghapusan = Column(Text, nullable=True)
    status_permintaan = Column(String(20), nullable=False, default="selesai")  # diajukan | diproses | selesai
    tanggal_pengajuan = Column(DateTime(timezone=True), default=_now, nullable=False)
    tanggal_diproses = Column(DateTime(timezone=True), nullable=True)


# 5. profil_pelamar
class ProfilPelamar(Base):
    __tablename__ = "profil_pelamar"
    id_profil = Column(String(36), primary_key=True, default=_uuid)
    id_pengguna = Column(String(36), ForeignKey("pengguna.id_pengguna", ondelete="CASCADE"), unique=True, nullable=False)
    ringkasan_profil = Column(Text, nullable=True)
    kota_domisili = Column(String(120), nullable=False, default="")
    universitas = Column(String(180), nullable=True)
    program_studi = Column(String(120), nullable=True)
    ipk = Column(String(16), nullable=True)
    tingkat_pendidikan = Column(String(80), nullable=True)
    status_kerja = Column(String(60), nullable=True, default="Mencari Kerja")
    pengalaman_kerja = Column(String(60), nullable=False, default="Fresh Graduate")
    nomor_telepon = Column(String(40), nullable=True)
    diperbarui_pada = Column(DateTime(timezone=True), default=_now, onupdate=_now, nullable=False)

    pengguna = relationship("Pengguna", back_populates="profil")


# 6. preferensi_pelamar
class PreferensiPelamar(Base):
    __tablename__ = "preferensi_pelamar"
    id_preferensi = Column(String(36), primary_key=True, default=_uuid)
    id_pengguna = Column(String(36), ForeignKey("pengguna.id_pengguna", ondelete="CASCADE"), unique=True, nullable=False)
    tanggal_diperbarui = Column(DateTime(timezone=True), default=_now, nullable=False)
    diperbarui_pada = Column(DateTime(timezone=True), default=_now, onupdate=_now, nullable=False)

    pengguna = relationship("Pengguna", back_populates="preferensi")
    details = relationship("DetailPreferensi", back_populates="preferensi", cascade="all, delete-orphan")


# 7. detail_preferensi
class DetailPreferensi(Base):
    __tablename__ = "detail_preferensi"
    id_detail_preferensi = Column(String(36), primary_key=True, default=_uuid)
    id_preferensi = Column(String(36), ForeignKey("preferensi_pelamar.id_preferensi", ondelete="CASCADE"), nullable=False, index=True)
    jenis_preferensi = Column(String(60), nullable=False)  # posisi_minat | lokasi | pengalaman
    nilai_preferensi = Column(String(200), nullable=False)

    preferensi = relationship("PreferensiPelamar", back_populates="details")


# 8. dokumen_cv
class DokumenCV(Base):
    __tablename__ = "dokumen_cv"
    id_dokumen_cv = Column(String(36), primary_key=True, default=_uuid)
    id_pengguna = Column(String(36), ForeignKey("pengguna.id_pengguna", ondelete="CASCADE"), nullable=False, index=True)
    nama_file_asli = Column(String(255), nullable=False)
    path_penyimpanan = Column(Text, nullable=False)
    format_file = Column(String(16), nullable=False)  # pdf | docx
    ukuran_file_byte = Column(Integer, nullable=False)
    status_dokumen = Column(String(20), nullable=False, default="tersimpan")
    teks_ekstrak = Column(Text, nullable=False, default="")
    tanggal_unggah = Column(DateTime(timezone=True), default=_now, nullable=False)

    pengguna = relationship("Pengguna", back_populates="dokumen_cvs")
    proses_list = relationship("ProsesCV", back_populates="dokumen_cv", cascade="all, delete-orphan")


# 9. proses_cv
class ProsesCV(Base):
    __tablename__ = "proses_cv"
    id_proses_cv = Column(String(36), primary_key=True, default=_uuid)
    id_dokumen_cv = Column(String(36), ForeignKey("dokumen_cv.id_dokumen_cv", ondelete="CASCADE"), nullable=False, index=True)
    status_proses = Column(String(20), nullable=False, default="berjalan")  # berjalan | selesai | gagal
    model_ai = Column(String(80), nullable=False, default="gemini-3.5-flash-lite")
    pesan_error = Column(Text, nullable=True)
    waktu_mulai = Column(DateTime(timezone=True), default=_now, nullable=False)
    waktu_selesai = Column(DateTime(timezone=True), nullable=True)

    dokumen_cv = relationship("DokumenCV", back_populates="proses_list")
    tahap_list = relationship("TahapProsesCV", back_populates="proses_cv", cascade="all, delete-orphan")
    hasil_evaluasi = relationship("HasilEvaluasi", back_populates="proses_cv", uselist=False, cascade="all, delete-orphan")
    hasil_ekstraksi = relationship("HasilEkstraksiCV", back_populates="proses_cv", uselist=False, cascade="all, delete-orphan")
    hasil_pencocokan = relationship("HasilPencocokan", back_populates="proses_cv", uselist=False, cascade="all, delete-orphan")


# 10. tahap_proses_cv
class TahapProsesCV(Base):
    __tablename__ = "tahap_proses_cv"
    id_tahap_proses = Column(String(36), primary_key=True, default=_uuid)
    id_proses_cv = Column(String(36), ForeignKey("proses_cv.id_proses_cv", ondelete="CASCADE"), nullable=False, index=True)
    nama_tahap = Column(String(80), nullable=False)
    status_tahap = Column(String(20), nullable=False, default="selesai")  # berjalan | selesai | gagal
    pesan_kesalahan = Column(Text, nullable=True)
    waktu_mulai = Column(DateTime(timezone=True), default=_now, nullable=False)
    waktu_selesai = Column(DateTime(timezone=True), nullable=True)

    proses_cv = relationship("ProsesCV", back_populates="tahap_list")


# 11. versi_rubrik
class VersiRubrik(Base):
    __tablename__ = "versi_rubrik"
    id_versi_rubrik = Column(String(36), primary_key=True, default=_uuid)
    nama_versi = Column(String(80), unique=True, nullable=False)
    keterangan = Column(Text, nullable=True)
    tanggal_berlaku = Column(DateTime(timezone=True), default=_now, nullable=False)
    status_aktif = Column(Boolean, default=True, nullable=False)

    kriteria_list = relationship("KriteriaEvaluasi", back_populates="versi_rubrik", cascade="all, delete-orphan")


# 12. kriteria_evaluasi
class KriteriaEvaluasi(Base):
    __tablename__ = "kriteria_evaluasi"
    id_kriteria_evaluasi = Column(String(36), primary_key=True, default=_uuid)
    id_versi_rubrik = Column(String(36), ForeignKey("versi_rubrik.id_versi_rubrik", ondelete="CASCADE"), nullable=False, index=True)
    nama_kriteria = Column(String(120), nullable=False)
    bobot = Column(Float, nullable=False, default=25.0)
    keterangan = Column(Text, nullable=True)

    versi_rubrik = relationship("VersiRubrik", back_populates="kriteria_list")


# 13. hasil_evaluasi
class HasilEvaluasi(Base):
    __tablename__ = "hasil_evaluasi"
    id_hasil_evaluasi = Column(String(36), primary_key=True, default=_uuid)
    id_proses_cv = Column(String(36), ForeignKey("proses_cv.id_proses_cv", ondelete="CASCADE"), unique=True, nullable=False)
    id_versi_rubrik = Column(String(36), ForeignKey("versi_rubrik.id_versi_rubrik", ondelete="SET NULL"), nullable=True)
    skor_total = Column(Integer, nullable=False)
    ringkasan_hasil = Column(Text, nullable=False, default="")
    kelebihan_json = Column(Text, nullable=False, default="[]")
    kekurangan_json = Column(Text, nullable=False, default="[]")
    keterampilan_kurang_json = Column(Text, nullable=False, default="[]")
    saran_perbaikan_json = Column(Text, nullable=False, default="[]")
    tanggal_hasil = Column(DateTime(timezone=True), default=_now, nullable=False)

    proses_cv = relationship("ProsesCV", back_populates="hasil_evaluasi")
    nilai_list = relationship("NilaiEvaluasi", back_populates="hasil_evaluasi", cascade="all, delete-orphan")


# 14. nilai_evaluasi
class NilaiEvaluasi(Base):
    __tablename__ = "nilai_evaluasi"
    id_nilai_evaluasi = Column(String(36), primary_key=True, default=_uuid)
    id_hasil_evaluasi = Column(String(36), ForeignKey("hasil_evaluasi.id_hasil_evaluasi", ondelete="CASCADE"), nullable=False, index=True)
    id_kriteria_evaluasi = Column(String(36), ForeignKey("kriteria_evaluasi.id_kriteria_evaluasi", ondelete="SET NULL"), nullable=True)
    nama_aspek = Column(String(120), nullable=False)
    nilai = Column(Integer, nullable=False)
    bobot_kriteria = Column(Float, nullable=False, default=25.0)
    catatan_perbaikan = Column(Text, nullable=False, default="")

    hasil_evaluasi = relationship("HasilEvaluasi", back_populates="nilai_list")


# 15. hasil_ekstraksi_cv
class HasilEkstraksiCV(Base):
    __tablename__ = "hasil_ekstraksi_cv"
    id_hasil_ekstraksi = Column(String(36), primary_key=True, default=_uuid)
    id_proses_cv = Column(String(36), ForeignKey("proses_cv.id_proses_cv", ondelete="CASCADE"), unique=True, nullable=False)
    teks_ringkasan = Column(Text, nullable=False, default="")
    waktu_ekstraksi = Column(DateTime(timezone=True), default=_now, nullable=False)

    proses_cv = relationship("ProsesCV", back_populates="hasil_ekstraksi")
    pendidikan_list = relationship("RiwayatPendidikanCV", back_populates="hasil_ekstraksi", cascade="all, delete-orphan")
    pengalaman_list = relationship("RiwayatPengalamanCV", back_populates="hasil_ekstraksi", cascade="all, delete-orphan")
    keterampilan_rel = relationship("EkstraksiKeterampilan", back_populates="hasil_ekstraksi", cascade="all, delete-orphan")


# 16. riwayat_pendidikan_cv
class RiwayatPendidikanCV(Base):
    __tablename__ = "riwayat_pendidikan_cv"
    id_riwayat_pendidikan = Column(String(36), primary_key=True, default=_uuid)
    id_hasil_ekstraksi = Column(String(36), ForeignKey("hasil_ekstraksi_cv.id_hasil_ekstraksi", ondelete="CASCADE"), nullable=False, index=True)
    nama_institusi = Column(String(180), nullable=False)
    jenjang_pendidikan = Column(String(60), nullable=True)
    program_studi = Column(String(120), nullable=True)
    tahun_mulai = Column(String(20), nullable=True)
    tahun_selesai = Column(String(20), nullable=True)
    ipk_nilai = Column(String(20), nullable=True)

    hasil_ekstraksi = relationship("HasilEkstraksiCV", back_populates="pendidikan_list")


# 17. riwayat_pengalaman_cv
class RiwayatPengalamanCV(Base):
    __tablename__ = "riwayat_pengalaman_cv"
    id_riwayat_pengalaman = Column(String(36), primary_key=True, default=_uuid)
    id_hasil_ekstraksi = Column(String(36), ForeignKey("hasil_ekstraksi_cv.id_hasil_ekstraksi", ondelete="CASCADE"), nullable=False, index=True)
    nama_perusahaan = Column(String(180), nullable=False)
    posisi_jabatan = Column(String(140), nullable=False)
    deskripsi_pekerjaan = Column(Text, nullable=True)
    tahun_mulai = Column(String(20), nullable=True)
    tahun_selesai = Column(String(20), nullable=True)

    hasil_ekstraksi = relationship("HasilEkstraksiCV", back_populates="pengalaman_list")


# 18. keterampilan
class Keterampilan(Base):
    __tablename__ = "keterampilan"
    id_keterampilan = Column(String(36), primary_key=True, default=_uuid)
    nama_keterampilan = Column(String(100), unique=True, nullable=False, index=True)


# 19. ekstraksi_keterampilan (M:N hasil_ekstraksi_cv <-> keterampilan)
class EkstraksiKeterampilan(Base):
    __tablename__ = "ekstraksi_keterampilan"
    id_hasil_ekstraksi = Column(String(36), ForeignKey("hasil_ekstraksi_cv.id_hasil_ekstraksi", ondelete="CASCADE"), primary_key=True)
    id_keterampilan = Column(String(36), ForeignKey("keterampilan.id_keterampilan", ondelete="CASCADE"), primary_key=True)

    hasil_ekstraksi = relationship("HasilEkstraksiCV", back_populates="keterampilan_rel")
    keterampilan = relationship("Keterampilan")


# 20. lowongan_keterampilan (M:N lowongan <-> keterampilan)
class LowonganKeterampilan(Base):
    __tablename__ = "lowongan_keterampilan"
    id_lowongan = Column(String(36), ForeignKey("lowongan.id_lowongan", ondelete="CASCADE"), primary_key=True)
    id_keterampilan = Column(String(36), ForeignKey("keterampilan.id_keterampilan", ondelete="CASCADE"), primary_key=True)
    jenis_kebutuhan = Column(String(30), nullable=False, default="wajib")  # wajib | nilai_tambah

    lowongan = relationship("Lowongan", back_populates="keterampilan_rel")
    keterampilan = relationship("Keterampilan")


# 21. perusahaan
class Perusahaan(Base):
    __tablename__ = "perusahaan"
    id_perusahaan = Column(String(36), primary_key=True, default=_uuid)
    nama_perusahaan = Column(String(180), nullable=False)
    bidang_industri = Column(String(120), nullable=False)
    lokasi = Column(String(120), nullable=False)
    alamat_lengkap = Column(Text, nullable=True)
    deskripsi = Column(Text, nullable=False)
    situs_web = Column(String(255), nullable=False)
    status_verifikasi = Column(String(20), nullable=False, default="menunggu", index=True)  # menunggu | aktif | ditangguhkan | ditolak
    alasan_status = Column(Text, nullable=True)
    dibuat_oleh = Column(String(36), ForeignKey("pengguna.id_pengguna", ondelete="SET NULL"), nullable=True)
    diverifikasi_oleh = Column(String(36), ForeignKey("pengguna.id_pengguna", ondelete="SET NULL"), nullable=True)
    tanggal_daftar = Column(DateTime(timezone=True), default=_now, nullable=False)
    diperbarui_pada = Column(DateTime(timezone=True), default=_now, onupdate=_now, nullable=False)

    lowongan_list = relationship("Lowongan", back_populates="perusahaan", cascade="all, delete-orphan")


# 22. sumber_api_lowongan
class SumberApiLowongan(Base):
    __tablename__ = "sumber_api_lowongan"
    id_sumber_api = Column(String(36), primary_key=True, default=_uuid)
    nama_penyedia = Column(String(120), nullable=False)
    url_endpoint = Column(String(255), nullable=False)
    deskripsi = Column(Text, nullable=True)
    jadwal_sinkronisasi = Column(String(60), nullable=True)
    status_aktif = Column(Boolean, default=True, nullable=False)

    riwayat_list = relationship("RiwayatSinkronisasi", back_populates="sumber_api", cascade="all, delete-orphan")


# 23. riwayat_sinkronisasi
class RiwayatSinkronisasi(Base):
    __tablename__ = "riwayat_sinkronisasi"
    id_riwayat_sinkronisasi = Column(String(36), primary_key=True, default=_uuid)
    id_sumber_api = Column(String(36), ForeignKey("sumber_api_lowongan.id_sumber_api", ondelete="CASCADE"), nullable=False)
    status_sinkronisasi = Column(String(20), nullable=False, default="selesai")
    waktu_mulai = Column(DateTime(timezone=True), default=_now, nullable=False)
    waktu_selesai = Column(DateTime(timezone=True), nullable=True)
    jumlah_data_diambil = Column(Integer, default=0, nullable=False)
    jumlah_data_ditambahkan = Column(Integer, default=0, nullable=False)
    ringkasan = Column(Text, nullable=True)
    pesan_kesalahan = Column(Text, nullable=True)

    sumber_api = relationship("SumberApiLowongan", back_populates="riwayat_list")


# 24. lowongan
class Lowongan(Base):
    __tablename__ = "lowongan"
    id_lowongan = Column(String(36), primary_key=True, default=_uuid)
    id_perusahaan = Column(String(36), ForeignKey("perusahaan.id_perusahaan", ondelete="CASCADE"), nullable=False, index=True)
    id_sumber_api = Column(String(36), ForeignKey("sumber_api_lowongan.id_sumber_api", ondelete="SET NULL"), nullable=True)
    id_riwayat_sinkronisasi = Column(String(36), ForeignKey("riwayat_sinkronisasi.id_riwayat_sinkronisasi", ondelete="SET NULL"), nullable=True)
    judul_posisi = Column(String(180), nullable=False)
    deskripsi_pekerjaan = Column(Text, nullable=False)
    kualifikasi = Column(Text, nullable=True)
    lokasi = Column(String(120), nullable=False)
    pengalaman_minimal = Column(Integer, default=0, nullable=False)
    gaji_minimum = Column(Integer, nullable=True)
    gaji_maksimum = Column(Integer, nullable=True)
    mata_uang = Column(String(10), default="IDR", nullable=False)
    status_lowongan = Column(String(20), nullable=False, default="terbuka", index=True)  # terbuka | ditutup
    dibuat_pada = Column(DateTime(timezone=True), default=_now, nullable=False)
    diperbarui_pada = Column(DateTime(timezone=True), default=_now, onupdate=_now, nullable=False)

    perusahaan = relationship("Perusahaan", back_populates="lowongan_list")
    keterampilan_rel = relationship("LowonganKeterampilan", back_populates="lowongan", cascade="all, delete-orphan")


# 25. hasil_pencocokan
class HasilPencocokan(Base):
    __tablename__ = "hasil_pencocokan"
    id_hasil_pencocokan = Column(String(36), primary_key=True, default=_uuid)
    id_proses_cv = Column(String(36), ForeignKey("proses_cv.id_proses_cv", ondelete="CASCADE"), unique=True, nullable=False)
    status_pencocokan = Column(String(20), nullable=False, default="selesai")
    waktu_pencocokan = Column(DateTime(timezone=True), default=_now, nullable=False)

    proses_cv = relationship("ProsesCV", back_populates="hasil_pencocokan")
    rekomendasi_list = relationship("DetailRekomendasi", back_populates="hasil_pencocokan", cascade="all, delete-orphan")


# 26. detail_rekomendasi
class DetailRekomendasi(Base):
    __tablename__ = "detail_rekomendasi"
    __table_args__ = (UniqueConstraint("id_hasil_pencocokan", "id_lowongan", name="uq_pencocokan_lowongan"),)
    id_detail_rekomendasi = Column(String(36), primary_key=True, default=_uuid)
    id_hasil_pencocokan = Column(String(36), ForeignKey("hasil_pencocokan.id_hasil_pencocokan", ondelete="CASCADE"), nullable=False, index=True)
    id_lowongan = Column(String(36), ForeignKey("lowongan.id_lowongan", ondelete="CASCADE"), nullable=False)
    skor_kesesuaian_skill = Column(Integer, nullable=False, default=0)
    skor_kesesuaian_pengalaman = Column(Integer, nullable=False, default=0)
    skor_kesesuaian_pendidikan = Column(Integer, nullable=False, default=0)
    skor_preferensi_kerja = Column(Integer, nullable=False, default=0)
    skor_kecocokan = Column(Integer, nullable=False)
    peringkat = Column(Integer, nullable=False, default=1)
    alasan_kecocokan = Column(Text, nullable=False)
    keterampilan_kurang_json = Column(Text, nullable=False, default="[]")

    hasil_pencocokan = relationship("HasilPencocokan", back_populates="rekomendasi_list")
    lowongan = relationship("Lowongan")


# Tabel pendukung fitur PRD: template_cv & perusahaan_favorit
class TemplateCV(Base):
    __tablename__ = "template_cv"
    id_template = Column(String(36), primary_key=True, default=_uuid)
    nama = Column(String(150), nullable=False)
    kategori = Column(String(80), nullable=False)
    deskripsi = Column(Text, nullable=False, default="")
    gaya = Column(String(30), nullable=False, default="klasik")
    aktif = Column(Boolean, default=True, nullable=False)


class PerusahaanFavorit(Base):
    __tablename__ = "perusahaan_favorit"
    id_pengguna = Column(String(36), ForeignKey("pengguna.id_pengguna", ondelete="CASCADE"), primary_key=True)
    id_perusahaan = Column(String(36), ForeignKey("perusahaan.id_perusahaan", ondelete="CASCADE"), primary_key=True)

    pengguna = relationship("Pengguna", back_populates="favorit")
    perusahaan = relationship("Perusahaan")
