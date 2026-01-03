-- --------------------------------------------------------
-- Schema for the Flask Personal Finance Tracker
-- --------------------------------------------------------

-- 1. Table for Categories
-- Stores the names of expense categories (e.g., Food, Rent, Transport).
CREATE TABLE categories (
    category_id INT AUTO_INCREMENT PRIMARY KEY,
    name VARCHAR(100) NOT NULL UNIQUE
);

-- Index for faster lookup by name (used for unique constraint)
CREATE UNIQUE INDEX idx_category_name ON categories(name);


-- 2. Table for Expenses (Individual Transactions)
-- Stores each expense record linked to a category.
CREATE TABLE expenses (
    expense_id INT AUTO_INCREMENT PRIMARY KEY,
    date DATE NOT NULL,
    amount DECIMAL(10, 2) NOT NULL,
    description VARCHAR(255),
    category_id INT NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    
    -- Foreign key constraint linking to the categories table
    FOREIGN KEY (category_id) REFERENCES categories(category_id)
        ON DELETE RESTRICT -- Prevents deleting a category if expenses are linked
        ON UPDATE CASCADE
);

-- Index for filtering expenses by date range (used in dashboard_data)
CREATE INDEX idx_expense_date ON expenses(date);
-- Index for category lookup
CREATE INDEX idx_expense_category ON expenses(category_id);


-- 3. Table for Monthly Income
-- Stores total monthly income for net flow calculation.
-- Uses a composite primary key (month_year) to enforce one entry per month.
CREATE TABLE income (
    month_year VARCHAR(7) PRIMARY KEY, -- Stores date in YYYY-MM format (e.g., '2025-12')
    amount DECIMAL(10, 2) NOT NULL
);

-- --------------------------------------------------------
-- Initial Seed Data (Optional but Recommended)
-- --------------------------------------------------------

-- Insert common categories
INSERT INTO categories (name) VALUES
('Groceries'),
('Rent'),
('Transport'),
('Utilities'),
('Entertainment'),
('Salary'), -- Although income is separate, this helps if income were tracked as a positive expense type
('Investments'),
('Health');

-- Example Income Data (Replace with actual data)
REPLACE INTO income (month_year, amount) VALUES
('2025-10', 50000.00),
('2025-11', 52000.00),
('2025-12', 51000.00);

-- Example Expense Data (Replace with actual data)
INSERT INTO expenses (date, amount, description, category_id) VALUES
('2025-12-05', 12000.00, 'Monthly rent payment', (SELECT category_id FROM categories WHERE name = 'Rent')),
('2025-12-08', 3500.50, 'Monthly groceries shopping', (SELECT category_id FROM categories WHERE name = 'Groceries')),
('2025-11-20', 250.00, 'Movie ticket', (SELECT category_id FROM categories WHERE name = 'Entertainment'));