import bcrypt
from sqlalchemy.orm import Session
from backend.config import SEED_SUPERADMIN_EMAIL, SEED_SUPERADMIN_NAME, SEED_SUPERADMIN_PASSWORD
from backend.database.models import (
    DetailPreferensi,
    Keterampilan,
    KriteriaEvaluasi,
    Lowongan,
    LowonganKeterampilan,
    Pengguna,
    Perusahaan,
    PreferensiPelamar,
    ProfilPelamar,
    RiwayatSinkronisasi,
    SumberApiLowongan,
    TemplateCV,
    VersiRubrik,
)


def hash_password(raw: str) -> str:
    return bcrypt.hashpw(raw.encode("utf-8"), bcrypt.gensalt(rounds=12)).decode("utf-8")


def get_or_create_skill(db: Session, nama: str) -> Keterampilan:
    clean = nama.strip()
    existing = db.query(Keterampilan).filter(Keterampilan.nama_keterampilan.ilike(clean)).first()
    if existing:
        return existing
    sk = Keterampilan(nama_keterampilan=clean[:100])
    db.add(sk)
    db.flush()
    return sk


def seed_database(db: Session):
    # 1. Akun bawaan 3 peran
    sa = db.query(Pengguna).filter_by(email=SEED_SUPERADMIN_EMAIL).first()
    if not sa:
        sa = Pengguna(
            nama_lengkap=SEED_SUPERADMIN_NAME,
            email=SEED_SUPERADMIN_EMAIL,
            kata_sandi_hash=hash_password(SEED_SUPERADMIN_PASSWORD),
            peran="super_admin",
            status_akun="aktif",
        )
        db.add(sa)
        db.flush()

    if not db.query(Pengguna).filter_by(email="admin@cvision.test").first():
        db.add(Pengguna(
            nama_lengkap="Admin Contoh",
            email="admin@cvision.test",
            kata_sandi_hash=hash_password("Admin12345"),
            peran="admin",
            status_akun="aktif",
        ))

    pel = db.query(Pengguna).filter_by(email="pelamar@cvision.test").first()
    if not pel:
        pel = Pengguna(
            nama_lengkap="Rani Pelamar",
            email="pelamar@cvision.test",
            kata_sandi_hash=hash_password("Pelamar123"),
            peran="pelamar",
            status_akun="aktif",
        )
        db.add(pel)
        db.flush()
        db.add(ProfilPelamar(
            id_pengguna=pel.id_pengguna,
            ringkasan_profil="Pengembang antarmuka web fokus pada HTML, CSS, JavaScript, React, dan Python.",
            kota_domisili="Jakarta",
            universitas="Universitas Nusantara (Fiktif)",
            program_studi="Teknik Informatika",
            ipk="3.78",
            tingkat_pendidikan="S1",
            status_kerja="Siap Bekerja",
            pengalaman_kerja="1-3 tahun",
        ))
        pref = PreferensiPelamar(id_pengguna=pel.id_pengguna)
        db.add(pref)
        db.flush()
        for k, v in [("posisi_minat", "Frontend Developer"), ("lokasi", "Jakarta"), ("pengalaman", "1-3 tahun")]:
            db.add(DetailPreferensi(id_preferensi=pref.id_preferensi, jenis_preferensi=k, nilai_preferensi=v))

    # 2. Rubrik evaluasi bawaan (versi_rubrik + kriteria_evaluasi)
    rubrik = db.query(VersiRubrik).filter_by(nama_versi="Rubrik CVision v1.0").first()
    if not rubrik:
        rubrik = VersiRubrik(
            nama_versi="Rubrik CVision v1.0",
            keterangan="Rubrik penilaian 4 aspek utama CV ramah ATS.",
            status_aktif=True,
        )
        db.add(rubrik)
        db.flush()
        for nama, bobot, ket in [
            ("Struktur & Keterbacaan (ATS)", 25.0, "Kerapian tata letak, hierarki judul, dan keterbacaan mesin ATS."),
            ("Relevansi Pengalaman", 30.0, "Kesesuaian riwayat kerja/proyek terhadap posisi yang dituju."),
            ("Dampak & Pencapaian Terukur", 20.0, "Penggunaan angka, metrik, dan kata kerja aktif pada pencapaian."),
            ("Kelengkapan Keterampilan", 25.0, "Kesesuaian keahlian teknis dan nonteknis yang tercantum."),
        ]:
            db.add(KriteriaEvaluasi(id_versi_rubrik=rubrik.id_versi_rubrik, nama_kriteria=nama, bobot=bobot, keterangan=ket))

    # 3. Sumber API Lowongan & Riwayat Sinkronisasi (contoh data awal)
    sumber = db.query(SumberApiLowongan).filter_by(nama_penyedia="Input Internal Admin CVision").first()
    if not sumber:
        sumber = SumberApiLowongan(
            nama_penyedia="Input Internal Admin CVision",
            url_endpoint="internal://admin-kurasi",
            deskripsi="Sumber data lowongan terverifikasi yang dikelola Admin & diverifikasi Super Admin.",
            jadwal_sinkronisasi="Manual / Real-time",
            status_aktif=True,
        )
        db.add(sumber)
        db.flush()
        db.add(RiwayatSinkronisasi(
            id_sumber_api=sumber.id_sumber_api,
            status_sinkronisasi="selesai",
            jumlah_data_diambil=8,
            jumlah_data_ditambahkan=8,
            ringkasan="Inisialisasi data perusahaan dan lowongan fiktif untuk pengujian.",
        ))

    # 4. Perusahaan & Lowongan fiktif (4 status sesuai aturan bisnis)
    companies = [
        ("Nusantara Digital Labs", "Teknologi Informasi", "Jakarta", "aktif", None,
         "Studio pengembangan perangkat lunak fiktif untuk produk web dan seluler skala menengah.", "https://nusantara-digital.example", [
             ("Frontend Developer", "Membangun antarmuka web responsif dengan HTML, CSS, JavaScript/React dan integrasi REST API.", 1, "Jakarta / Hybrid", ["HTML", "CSS", "JavaScript", "React", "TypeScript", "Git"]),
             ("Backend Python Engineer", "Merancang API FastAPI/Python dan skema PostgreSQL yang andal.", 2, "Jakarta", ["Python", "FastAPI", "PostgreSQL", "SQL", "REST API", "Docker"]),
         ]),
        ("Kopi Karya Retail", "Ritel & F&B", "Bandung", "aktif", None,
         "Jaringan kedai kopi fiktif yang memperkuat tim pemasaran digital dan keuangan.", "https://kopikarya.example", [
             ("Digital Marketing Specialist", "Mengelola kampanye digital, SEO, konten, dan analitik performa.", 1, "Bandung", ["SEO", "Google Analytics", "Content Marketing", "Copywriting"]),
             ("Staf Administrasi Keuangan", "Mencatat transaksi harian, rekonsiliasi kas, dan laporan keuangan bulanan.", 0, "Bandung", ["Microsoft Excel", "Akuntansi", "Pelaporan Keuangan"]),
         ]),
        ("Lintas Data Analitika", "Konsultan Data", "Surabaya", "aktif", None,
         "Konsultan analitik fiktif yang membantu bisnis mengambil keputusan berbasis data.", "https://lintasdata.example", [
             ("Data Analyst", "Mengolah data dengan SQL dan Python, membuat dasbor dan rekomendasi bisnis.", 1, "Surabaya / Remote", ["SQL", "Python", "Tableau", "Statistika", "Excel"]),
         ]),
        ("Ruang Kreasi Studio", "Desain & Kreatif", "Yogyakarta", "aktif", None,
         "Studio desain fiktif untuk identitas merek dan antarmuka produk digital.", "https://ruangkreasi.example", [
             ("UI/UX Designer", "Merancang alur pengguna, wireframe, prototipe Figma, dan design system.", 1, "Yogyakarta / Remote", ["Figma", "Riset Pengguna", "Prototyping", "Design System"]),
         ]),
        ("Sehat Sentosa Klinik", "Kesehatan", "Medan", "menunggu", None,
         "Klinik fiktif yang menunggu verifikasi Super Admin (belum tampil di rekomendasi).", "https://sehatsentosa.example", [
             ("Staf Pendaftaran Pasien", "Melayani pendaftaran pasien dan rekam administrasi.", 0, "Medan", ["Komunikasi", "Microsoft Excel"]),
         ]),
        ("Samudra Logistik Prima", "Logistik", "Semarang", "ditangguhkan", "Data kontak perusahaan tidak dapat diverifikasi (contoh uji).",
         "Perusahaan logistik fiktif berstatus ditangguhkan untuk pengujian aturan bisnis.", "https://samudralogistik.example", [
             ("Koordinator Gudang", "Mengawasi arus barang dan akurasi stok gudang.", 2, "Semarang", ["Manajemen Inventaris", "Microsoft Excel"]),
         ]),
        ("Cakra Properti Mandiri", "Properti", "Bekasi", "ditolak", "Situs web resmi belum dapat diakses (contoh uji).",
         "Pengembang properti fiktif berstatus ditolak untuk menguji alur perbaikan oleh Admin.", "https://cakraproperti.example", []),
    ]

    for nama, ind, lok, status, alasan, desk, web, jobs in companies:
        if db.query(Perusahaan).filter_by(nama_perusahaan=nama).first():
            continue
        co = Perusahaan(
            nama_perusahaan=nama,
            bidang_industri=ind,
            lokasi=lok,
            deskripsi=desk,
            situs_web=web,
            status_verifikasi=status,
            alasan_status=alasan,
            dibuat_oleh=sa.id_pengguna,
            diverifikasi_oleh=None if status == "menunggu" else sa.id_pengguna,
        )
        db.add(co)
        db.flush()
        for judul, jdesk, exp, jlok, skills in jobs:
            job = Lowongan(
                id_perusahaan=co.id_perusahaan,
                id_sumber_api=sumber.id_sumber_api,
                judul_posisi=judul,
                deskripsi_pekerjaan=jdesk,
                lokasi=jlok,
                pengalaman_minimal=exp,
                status_lowongan="terbuka",
            )
            db.add(job)
            db.flush()
            for s in skills:
                sk = get_or_create_skill(db, s)
                db.add(LowonganKeterampilan(id_lowongan=job.id_lowongan, id_keterampilan=sk.id_keterampilan, jenis_kebutuhan="wajib"))

    # 5. Template CV bawaan
    templates = [
        ("Klasik Rapi", "Korporat", "klasik", "Tata letak tradisional ramah ATS untuk perbankan, hukum, dan administrasi."),
        ("Modern Biru", "Teknologi", "modern", "Bersih dengan aksen biru, cocok untuk developer, analis, dan produk."),
        ("Ringkas Satu Halaman", "Fresh Graduate", "ringkas", "Format padat satu halaman untuk lulusan baru dan magang."),
        ("Kreatif Hijau", "Kreatif", "kreatif", "Sentuhan warna segar untuk desainer, penulis, dan pemasar."),
        ("ATS Profesional", "Korporat", "ringkas", "Struktur sederhana tanpa elemen rumit agar mudah dibaca sistem rekrutmen."),
        ("Portofolio Developer", "Teknologi", "modern", "Menonjolkan proyek, tumpukan teknologi, dan tautan repositori."),
    ]
    for nama, kat, gaya, desk in templates:
        if not db.query(TemplateCV).filter_by(nama=nama).first():
            db.add(TemplateCV(nama=nama, kategori=kat, gaya=gaya, deskripsi=desk, aktif=True))

    db.commit()
