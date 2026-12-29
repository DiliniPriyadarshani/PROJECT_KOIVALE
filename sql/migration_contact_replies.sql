-- Run this ONCE in phpMyAdmin (SQL tab) on your existing koivale_db
-- to enable Admin inbox & reply support on contact_messages without deleting data.

USE koivale_db;

ALTER TABLE contact_messages
    ADD COLUMN user_id     INT UNSIGNED NULL AFTER id,
    ADD COLUMN status      ENUM('New', 'Replied') NOT NULL DEFAULT 'New' AFTER message,
    ADD COLUMN admin_reply TEXT NULL AFTER status,
    ADD COLUMN replied_by  INT UNSIGNED NULL AFTER admin_reply,
    ADD COLUMN replied_at  TIMESTAMP NULL DEFAULT NULL AFTER replied_by,
    ADD INDEX idx_contact_user (user_id),
    ADD INDEX idx_contact_status (status),
    ADD CONSTRAINT fk_contact_user       FOREIGN KEY (user_id)    REFERENCES users(id) ON DELETE SET NULL,
    ADD CONSTRAINT fk_contact_replied_by FOREIGN KEY (replied_by) REFERENCES users(id) ON DELETE SET NULL;
