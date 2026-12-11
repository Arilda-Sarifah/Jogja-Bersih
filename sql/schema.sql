-- Skema database Jogja Bersih (MySQL 8 / MariaDB 10.5+)
-- Semua waktu disimpan dalam UTC.

CREATE TABLE IF NOT EXISTS users (
  id            INT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
  nama          VARCHAR(100) NOT NULL,
  email         VARCHAR(150) NOT NULL,
  no_hp         VARCHAR(20)  NOT NULL,
  password_hash VARCHAR(255) NOT NULL,
  role          ENUM('warga','petugas') NOT NULL DEFAULT 'warga',
  is_active     TINYINT(1)   NOT NULL DEFAULT 1,
  is_demo       TINYINT(1)   NOT NULL DEFAULT 0,
  created_at    DATETIME     NOT NULL,
  UNIQUE KEY uq_users_email (email),
  UNIQUE KEY uq_users_hp (no_hp)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS reports (
  id              INT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
  user_id         INT UNSIGNED NOT NULL,
  latitude        DOUBLE NOT NULL,
  longitude       DOUBLE NOT NULL,
  gps_accuracy_m  DOUBLE NULL,
  location_source ENUM('gps','manual') NOT NULL DEFAULT 'gps',
  exif_latitude   DOUBLE NULL,
  exif_longitude  DOUBLE NULL,
  exif_distance_m DOUBLE NULL,
  photo_path      VARCHAR(255) NOT NULL COMMENT 'relatif terhadap UPLOAD_DIR',
  thumb_path      VARCHAR(255) NOT NULL,
  photo_sha256    CHAR(64) NOT NULL,
  description     VARCHAR(500) NOT NULL DEFAULT '',
  status          ENUM('menunggu','terverifikasi','ditolak','selesai') NOT NULL DEFAULT 'menunggu',
  severity        TINYINT UNSIGNED NULL COMMENT '1 ringan .. 4 kritis, diisi petugas',
  volume_m3       DOUBLE NULL,
  review_note     VARCHAR(500) NOT NULL DEFAULT '',
  reviewed_by     INT UNSIGNED NULL,
  reviewed_at     DATETIME NULL,
  resolved_at     DATETIME NULL,
  is_demo         TINYINT(1) NOT NULL DEFAULT 0,
  created_at      DATETIME NOT NULL,
  UNIQUE KEY uq_reports_photo (photo_sha256),
  KEY idx_reports_user_loc (user_id, latitude, longitude),
  KEY idx_reports_status_time (status, created_at),
  CONSTRAINT fk_reports_user FOREIGN KEY (user_id) REFERENCES users(id),
  CONSTRAINT fk_reports_reviewer FOREIGN KEY (reviewed_by) REFERENCES users(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS review_logs (
  id          INT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
  report_id   INT UNSIGNED NOT NULL,
  officer_id  INT UNSIGNED NOT NULL,
  from_status VARCHAR(20) NOT NULL,
  to_status   VARCHAR(20) NOT NULL,
  severity    TINYINT UNSIGNED NULL,
  note        VARCHAR(500) NOT NULL DEFAULT '',
  created_at  DATETIME NOT NULL,
  KEY idx_logs_report (report_id),
  CONSTRAINT fk_logs_report FOREIGN KEY (report_id) REFERENCES reports(id) ON DELETE CASCADE,
  CONSTRAINT fk_logs_officer FOREIGN KEY (officer_id) REFERENCES users(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS facilities (
  id               INT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
  name             VARCHAR(120) NOT NULL,
  type             ENUM('tps','tps3r','kontainer','tong') NOT NULL,
  latitude         DOUBLE NOT NULL,
  longitude        DOUBLE NOT NULL,
  service_radius_m INT UNSIGNED NOT NULL,
  is_active        TINYINT(1) NOT NULL DEFAULT 1,
  is_demo          TINYINT(1) NOT NULL DEFAULT 0,
  created_at       DATETIME NOT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS decisions (
  id             INT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
  title          VARCHAR(150) NOT NULL,
  action_type    ENUM('tambah_tempat_sampah','angkut','patroli','edukasi','lainnya') NOT NULL,
  latitude       DOUBLE NOT NULL,
  longitude      DOUBLE NOT NULL,
  priority_score DOUBLE NULL,
  note           VARCHAR(1000) NOT NULL DEFAULT '',
  status         ENUM('rencana','berjalan','selesai','batal') NOT NULL DEFAULT 'rencana',
  due_date       DATE NULL,
  created_by     INT UNSIGNED NOT NULL,
  created_at     DATETIME NOT NULL,
  updated_at     DATETIME NOT NULL,
  CONSTRAINT fk_decisions_user FOREIGN KEY (created_by) REFERENCES users(id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
