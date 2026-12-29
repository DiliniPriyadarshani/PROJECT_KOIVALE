-- ============================================================================
-- KOIVALE Sample Seed Data (Development / ICT Expo 5.0 Demo)
-- Run AFTER schema.sql against koivale_flask.
--
-- Demo Accounts (passwords hashed with Werkzeug scrypt):
--   Admin    : admin@koivale.lk    / Admin@123
--   Owner    : owner@koivale.lk    / Owner@123
--   Employee : employee@koivale.lk / Staff@123
--   Customer : buyer@koivale.lk    / Buyer@123
--   Customer : reefshop@koivale.lk / Buyer@123
-- ============================================================================

USE koivale_flask;

INSERT INTO users (full_name, email, password_hash, role, phone, company_name, country) VALUES
('Dilini Priyadarshani', 'admin@koivale.lk',
 'scrypt:32768:8:1$XtfXQIiCKuhLOdcf$2202bdea2d46d2090be5d245f4205d30c4016631bb9726e811a13f881f51b2568c29375b8ddb683d49323c4184d94becc8f468c549e4fb36fd8378d0bdabf50d',
 'Admin', '+94 77 100 2001', 'KOIVALE Farm', 'Sri Lanka'),
('Nimal Perera', 'owner@koivale.lk',
 'scrypt:32768:8:1$Y1gS1RK1FM0AefK0$b317de6f1c3e7a01c146c227d931cf3f434b016831b4fd50b40635f836e3a54388fc1933826694c2f10c29ed9aabef2588a89dc3ccb306e4f738ab4af7a98276',
 'Owner', '+94 77 100 2002', 'KOIVALE Farm', 'Sri Lanka'),
('Kasun Fernando', 'employee@koivale.lk',
 'scrypt:32768:8:1$ZldjwEquQJPiVjcc$5222e034d99837e3678e5b11608847f1e8a92b727dfa80fc41b4cfdcaf74baa74e64785a2fec1e09f674c14374e926274107d1bc73fadbb08b11ca68c73a4e56',
 'Employee', '+94 77 100 2003', 'KOIVALE Farm', 'Sri Lanka'),
('Amara Jayawardena', 'buyer@koivale.lk',
 'scrypt:32768:8:1$Ac8QHCGctUCoR65D$5ff93b03655c63576031b18f76a74393daf0996563bada37b2de48e14e22ae5d5c532efb8831ec0feab20331a1fdf15e7af156c7c0f9b2783188a44097e296e3',
 'Customer', '+94 71 450 8821', 'Lanka Aqua Gallery', 'Sri Lanka'),
('Elena Vance', 'reefshop@koivale.lk',
 'scrypt:32768:8:1$Ac8QHCGctUCoR65D$5ff93b03655c63576031b18f76a74393daf0996563bada37b2de48e14e22ae5d5c532efb8831ec0feab20331a1fdf15e7af156c7c0f9b2783188a44097e296e3',
 'Customer', '+65 6555 0142', 'Emerald Fin Traders', 'Singapore');

INSERT INTO tanks (code, name, capacity, location, notes, status) VALUES
('TNK-01', 'North Pond A', 450, 'Outdoor Pond Bay 1', 'Primary concrete koi grow-out pond with bio-filtration.', 'Active'),
('TNK-02', 'North Pond B', 400, 'Outdoor Pond Bay 2', 'Dedicated to Sanke and Showa lines.', 'Active'),
('TNK-03', 'Glass Rack A', 600, 'Indoor Hatchery Hall', 'Heated display and conditioning rack for Betta and Guppy.', 'Active'),
('TNK-04', 'Cement Tank 4', 500, 'East Covered Shed', 'High-oxygen tank for Goldfish and Molly batches.', 'Active'),
('TNK-05', 'Quarantine Unit Q1', 200, 'West Isolation Zone', 'Acclimation and observation unit.', 'Maintenance'),
('TNK-06', 'Legacy Tank 0', 180, 'Old Shed Corner', 'Retired from production pending relining.', 'Inactive');

INSERT INTO species (name, scientific_name, category, description, care_notes, reference_price, min_order_qty, image_filename, is_featured, is_active) VALUES
('Kohaku Koi', 'Cyprinus rubrofuscus', 'Koi',
 'Classic white-bodied Japanese koi accented with bold crimson-red patterns. Farm-bred in deep outdoor ponds for crisp colour contrast and steady fin growth.',
 'Cool to temperate water (18-26°C), pH 7.0-7.8, strong biological filtration.',
 1850.00, 10, 'species-kohaku.jpg', 1, 1),
('Halfmoon Betta', 'Betta splendens', 'Betta',
 'Show-grade Halfmoon Bettas featuring symmetrical 180-degree caudal fins in warm gold, cream, and ruby tones. Conditioned individually prior to wholesale dispatch.',
 'Warm calm water (24-28°C), pH 6.5-7.5, gentle surface flow.',
 750.00, 15, 'species-betta.jpg', 1, 1),
('Ranchu Goldfish', 'Carassius auratus', 'Goldfish',
 'Compact, rounded ornamental goldfish prized for smooth arched backs and lively pearl-orange colouration. Well-suited for retail aquariums and courtyard basins.',
 'Cool water (18-24°C), pH 7.0-7.6, generous aeration.',
 620.00, 20, 'species-goldfish.jpg', 1, 1),
('Taisho Sanke Koi', 'Cyprinus rubrofuscus', 'Koi',
 'Tri-colour ornamental koi combining porcelain white, deep red hi, and balanced sumi ink markings. Raised alongside Kohaku in outdoor grow-out ponds.',
 'Temperate ponds (18-26°C), pH 7.0-7.8, spacious swimming zone.',
 2200.00, 10, 'species-kohaku.jpg', 0, 1),
('Platinum Guppy Pair', 'Poecilia reticulata', 'Guppy',
 'Hardy, shimmering livebearers bred for uniform tail fan shape and crisp pearl-gold sheen. Popular high-turnover wholesale line for retail shops.',
 'Tropical water (22-27°C), pH 6.8-7.6, planted cover recommended.',
 180.00, 50, 'species-betta.jpg', 0, 1),
('Golden Molly', 'Poecilia sphenops', 'Molly',
 'Active, peaceful livebearers with warm metallic gold bodies. Acclimated cleanly to community retail tanks.',
 'Tropical water (23-28°C), pH 7.2-8.0, clean alkaline water.',
 160.00, 50, 'species-goldfish.jpg', 0, 1);

INSERT INTO batches (batch_code, species_id, tank_id, start_date, initial_quantity, current_quantity, status, notes, created_by) VALUES
('BCH-2026-001', 1, 1, '2026-09-10', 240, 228, 'Ready', 'Strong colour development across first grading pass.', 3),
('BCH-2026-002', 4, 2, '2026-09-24', 180, 174, 'Growing', 'Steady feeding response; outdoor pond shade net installed.', 3),
('BCH-2026-003', 2, 3, '2026-10-08', 150, 145, 'Ready', 'Conditioned Halfmoon males ready for wholesale quotes.', 3),
('BCH-2026-004', 3, 4, '2026-10-19', 260, 252, 'Active', 'Uniform pearl-orange fry raised on sinking pellets.', 1),
('BCH-2026-005', 5, 3, '2026-11-02', 320, 310, 'Growing', 'Consistent fin length and healthy swimming activity.', 3),
('BCH-2026-006', 6, 4, '2026-11-15', 200, 196, 'Active', 'New family-tank trial batch transferred to Tank 4.', 1);

INSERT INTO stock_adjustments (batch_id, adjustment_type, quantity_change, previous_quantity, new_quantity, reason, adjusted_by) VALUES
(1, 'Subtract', -4, 232, 228, 'Manual recount after moving fish for pond cleaning', 1),
(4, 'Add', 2, 250, 252, 'Corrected initial transfer tally count', 1);

INSERT INTO mortality_records (batch_id, record_date, count, cause_note, recorded_by) VALUES
(1, '2026-10-02', 5, 'Mild stress following heavy monsoon rain', 3),
(1, '2026-11-09', 3, 'Isolate swim-bladder issue; water parameters checked', 3),
(2, '2026-10-21', 6, 'Temperature fluctuation overnight', 3),
(3, '2026-11-12', 5, 'Routine loss during conditioning transition', 3),
(4, '2026-11-28', 8, 'Juvenile mortality during early grow-out', 1),
(5, '2026-12-03', 10, 'Overcrowding adjustment and weak fry loss', 3),
(6, '2026-12-10', 4, 'Acclimation stress after tank transfer', 3);

INSERT INTO enquiries (enquiry_code, customer_id, message, status, admin_note) VALUES
('ENQ-2026-001', 4, 'Looking for healthy Kohaku Koi and Halfmoon Bettas for our Colombo retail showroom restock next month.', 'Quoted', 'Stock verified in TNK-01 and TNK-03. Quotation sent.'),
('ENQ-2026-002', 5, 'Interested in wholesale availability of Ranchu Goldfish and Platinum Guppy Pairs. Please share unit pricing.', 'In review', 'Checking upcoming batch readiness in TNK-04.'),
('ENQ-2026-003', 4, 'Would like to enquire about Taisho Sanke Koi for a client pond project.', 'New', NULL);

INSERT INTO enquiry_items (enquiry_id, species_id, quantity) VALUES
(1, 1, 30),
(1, 2, 40),
(2, 3, 50),
(2, 5, 100),
(3, 4, 15);

INSERT INTO quotations (quotation_code, enquiry_id, customer_id, grand_total, valid_until, status, notes, created_by) VALUES
('QUO-2026-001', 1, 4, 83500.00, '2027-01-15', 'Sent',
 'Prices quoted in LKR for farm-gate pickup or agreed local handover. Validity subject to live stock confirmation.', 1);

INSERT INTO quotation_items (quotation_id, species_id, quantity, unit_price, line_total) VALUES
(1, 1, 30, 1800.00, 54000.00),
(1, 2, 40, 737.50, 29500.00);
