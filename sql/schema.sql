-- ============================================================================
-- KOIVALE: Smart Ornamental Fish Farm Management & Wholesale Enquiry System
-- Database: koivale_flask (MySQL 8.0 / MariaDB 10.4+ via XAMPP)
-- Core MVP schema only (no stretch or out-of-scope tables)
-- ============================================================================

CREATE DATABASE IF NOT EXISTS koivale_flask
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;

USE koivale_flask;

SET FOREIGN_KEY_CHECKS = 0;
DROP TABLE IF EXISTS contact_messages;
DROP TABLE IF EXISTS quotation_items;
DROP TABLE IF EXISTS quotations;
DROP TABLE IF EXISTS enquiry_items;
DROP TABLE IF EXISTS enquiries;
DROP TABLE IF EXISTS mortality_records;
DROP TABLE IF EXISTS stock_adjustments;
DROP TABLE IF EXISTS batches;
DROP TABLE IF EXISTS species;
DROP TABLE IF EXISTS tanks;
DROP TABLE IF EXISTS users;
SET FOREIGN_KEY_CHECKS = 1;

-- 1. Users & Role-Based Access
CREATE TABLE users (
    id              INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    full_name       VARCHAR(120) NOT NULL,
    email           VARCHAR(160) NOT NULL UNIQUE,
    password_hash   VARCHAR(255) NOT NULL,
    role            ENUM('Customer', 'Employee', 'Admin', 'Owner') NOT NULL DEFAULT 'Customer',
    phone           VARCHAR(40) NULL,
    company_name    VARCHAR(140) NULL,
    country         VARCHAR(80) NULL DEFAULT 'Sri Lanka',
    is_active       TINYINT(1) NOT NULL DEFAULT 1,
    created_at      TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at      TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    INDEX idx_users_role (role),
    INDEX idx_users_active (is_active)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 2. Tanks
CREATE TABLE tanks (
    id              INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    code            VARCHAR(32) NOT NULL UNIQUE,
    name            VARCHAR(120) NOT NULL,
    capacity        INT UNSIGNED NOT NULL,
    location        VARCHAR(140) NOT NULL,
    notes           TEXT NULL,
    status          ENUM('Active', 'Maintenance', 'Inactive') NOT NULL DEFAULT 'Active',
    created_at      TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at      TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    CHECK (capacity > 0),
    INDEX idx_tanks_status (status)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 3. Ornamental Fish Species Catalogue (Explore Fish)
CREATE TABLE species (
    id                  INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    name                VARCHAR(120) NOT NULL UNIQUE,
    scientific_name     VARCHAR(160) NULL,
    category            VARCHAR(80) NOT NULL,
    description         TEXT NULL,
    care_notes          VARCHAR(255) NULL,
    reference_price     DECIMAL(12, 2) NOT NULL DEFAULT 0.00,
    min_order_qty       INT UNSIGNED NOT NULL DEFAULT 10,
    image_filename      VARCHAR(180) NULL,
    is_featured         TINYINT(1) NOT NULL DEFAULT 0,
    is_active           TINYINT(1) NOT NULL DEFAULT 1,
    created_at          TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at          TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    CHECK (reference_price >= 0),
    CHECK (min_order_qty >= 1),
    INDEX idx_species_category (category),
    INDEX idx_species_active (is_active)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 4. Batches
CREATE TABLE batches (
    id                  INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    batch_code          VARCHAR(40) NOT NULL UNIQUE,
    species_id          INT UNSIGNED NOT NULL,
    tank_id             INT UNSIGNED NOT NULL,
    start_date          DATE NOT NULL,
    initial_quantity    INT UNSIGNED NOT NULL,
    current_quantity    INT UNSIGNED NOT NULL,
    status              ENUM('Active', 'Growing', 'Ready', 'Closed') NOT NULL DEFAULT 'Active',
    notes               TEXT NULL,
    created_by          INT UNSIGNED NULL,
    created_at          TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at          TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    CONSTRAINT fk_batches_species FOREIGN KEY (species_id) REFERENCES species(id) ON UPDATE CASCADE,
    CONSTRAINT fk_batches_tank    FOREIGN KEY (tank_id)    REFERENCES tanks(id)   ON UPDATE CASCADE,
    CONSTRAINT fk_batches_user    FOREIGN KEY (created_by) REFERENCES users(id)   ON DELETE SET NULL,
    CHECK (initial_quantity > 0),
    CHECK (current_quantity >= 0),
    INDEX idx_batches_species (species_id),
    INDEX idx_batches_tank (tank_id),
    INDEX idx_batches_status (status)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 5. Manual Stock Adjustments Audit Log
CREATE TABLE stock_adjustments (
    id                  INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    batch_id            INT UNSIGNED NOT NULL,
    adjustment_type     ENUM('Add', 'Subtract', 'Set') NOT NULL,
    quantity_change     INT NOT NULL,
    previous_quantity   INT UNSIGNED NOT NULL,
    new_quantity        INT UNSIGNED NOT NULL,
    reason              VARCHAR(255) NOT NULL,
    adjusted_by         INT UNSIGNED NOT NULL,
    created_at          TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_stock_adj_batch FOREIGN KEY (batch_id)    REFERENCES batches(id) ON UPDATE CASCADE,
    CONSTRAINT fk_stock_adj_user  FOREIGN KEY (adjusted_by) REFERENCES users(id)   ON UPDATE CASCADE,
    CHECK (new_quantity >= 0),
    INDEX idx_stock_adj_batch (batch_id),
    INDEX idx_stock_adj_created (created_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 6. Mortality Records (saving reduces batch stock in the same DB transaction)
CREATE TABLE mortality_records (
    id                  INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    batch_id            INT UNSIGNED NOT NULL,
    record_date         DATE NOT NULL,
    count               INT UNSIGNED NOT NULL,
    cause_note          VARCHAR(255) NOT NULL,
    recorded_by         INT UNSIGNED NOT NULL,
    created_at          TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_mortality_batch FOREIGN KEY (batch_id)    REFERENCES batches(id) ON UPDATE CASCADE,
    CONSTRAINT fk_mortality_user  FOREIGN KEY (recorded_by) REFERENCES users(id)   ON UPDATE CASCADE,
    CHECK (count > 0),
    INDEX idx_mortality_batch (batch_id),
    INDEX idx_mortality_date (record_date)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 7. Wholesale Enquiries
CREATE TABLE enquiries (
    id                  INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    enquiry_code        VARCHAR(40) NOT NULL UNIQUE,
    customer_id         INT UNSIGNED NOT NULL,
    message             TEXT NULL,
    status              ENUM('New', 'In review', 'Quoted', 'Closed') NOT NULL DEFAULT 'New',
    admin_note          TEXT NULL,
    created_at          TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at          TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    CONSTRAINT fk_enquiries_customer FOREIGN KEY (customer_id) REFERENCES users(id) ON UPDATE CASCADE,
    INDEX idx_enquiries_customer (customer_id),
    INDEX idx_enquiries_status (status)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE enquiry_items (
    id                  INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    enquiry_id          INT UNSIGNED NOT NULL,
    species_id          INT UNSIGNED NOT NULL,
    quantity            INT UNSIGNED NOT NULL,
    CONSTRAINT fk_enq_items_enquiry FOREIGN KEY (enquiry_id) REFERENCES enquiries(id) ON DELETE CASCADE,
    CONSTRAINT fk_enq_items_species FOREIGN KEY (species_id) REFERENCES species(id)   ON UPDATE CASCADE,
    CHECK (quantity > 0),
    INDEX idx_enq_items_enquiry (enquiry_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 8. Quotations (linked to an enquiry; totals calculated on server, single currency)
CREATE TABLE quotations (
    id                  INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    quotation_code      VARCHAR(40) NOT NULL UNIQUE,
    enquiry_id          INT UNSIGNED NOT NULL,
    customer_id         INT UNSIGNED NOT NULL,
    grand_total         DECIMAL(14, 2) NOT NULL DEFAULT 0.00,
    valid_until         DATE NOT NULL,
    status              ENUM('Draft', 'Sent', 'Accepted', 'Rejected') NOT NULL DEFAULT 'Draft',
    notes               TEXT NULL,
    created_by          INT UNSIGNED NOT NULL,
    created_at          TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at          TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    CONSTRAINT fk_quot_enquiry  FOREIGN KEY (enquiry_id)  REFERENCES enquiries(id) ON UPDATE CASCADE,
    CONSTRAINT fk_quot_customer FOREIGN KEY (customer_id) REFERENCES users(id)     ON UPDATE CASCADE,
    CONSTRAINT fk_quot_creator  FOREIGN KEY (created_by)  REFERENCES users(id)     ON UPDATE CASCADE,
    CHECK (grand_total >= 0),
    INDEX idx_quot_enquiry (enquiry_id),
    INDEX idx_quot_customer (customer_id),
    INDEX idx_quot_status (status)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE quotation_items (
    id                  INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    quotation_id        INT UNSIGNED NOT NULL,
    species_id          INT UNSIGNED NOT NULL,
    quantity            INT UNSIGNED NOT NULL,
    unit_price          DECIMAL(12, 2) NOT NULL,
    line_total          DECIMAL(14, 2) NOT NULL,
    CONSTRAINT fk_quot_items_quotation FOREIGN KEY (quotation_id) REFERENCES quotations(id) ON DELETE CASCADE,
    CONSTRAINT fk_quot_items_species   FOREIGN KEY (species_id)   REFERENCES species(id)    ON UPDATE CASCADE,
    CHECK (quantity > 0),
    CHECK (unit_price >= 0),
    CHECK (line_total >= 0),
    INDEX idx_quot_items_quotation (quotation_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 9. Public & Customer Contact Messages (Admin inbox + replies)
CREATE TABLE contact_messages (
    id                  INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    user_id             INT UNSIGNED NULL,
    sender_name         VARCHAR(120) NOT NULL,
    sender_email        VARCHAR(160) NOT NULL,
    subject             VARCHAR(160) NOT NULL,
    message             TEXT NOT NULL,
    status              ENUM('New', 'Replied') NOT NULL DEFAULT 'New',
    admin_reply         TEXT NULL,
    replied_by          INT UNSIGNED NULL,
    replied_at          TIMESTAMP NULL DEFAULT NULL,
    created_at          TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_contact_user       FOREIGN KEY (user_id)    REFERENCES users(id) ON DELETE SET NULL,
    CONSTRAINT fk_contact_replied_by FOREIGN KEY (replied_by) REFERENCES users(id) ON DELETE SET NULL,
    INDEX idx_contact_user (user_id),
    INDEX idx_contact_status (status)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
