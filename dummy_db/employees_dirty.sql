-- Dirty Employee Database for Testing Data Cleaning
-- Contains various data quality issues: duplicates, missing values, inconsistent formats, outliers

CREATE TABLE employees (
    emp_id VARCHAR(20),
    first_name VARCHAR(50),
    last_name VARCHAR(50),
    email VARCHAR(100),
    phone VARCHAR(20),
    hire_date VARCHAR(20),
    salary VARCHAR(20),
    department VARCHAR(50),
    position VARCHAR(50),
    manager_id VARCHAR(20),
    address TEXT,
    city VARCHAR(50),
    state VARCHAR(10),
    zip_code VARCHAR(10),
    performance_rating VARCHAR(10),
    last_promotion_date VARCHAR(20)
);

-- Clean data
INSERT INTO employees VALUES
('EMP001', 'John', 'Doe', 'john.doe@company.com', '555-0101', '2020-01-15', '75000', 'Engineering', 'Senior Developer', 'EMP010', '123 Main St', 'New York', 'NY', '10001', '4.5', '2022-06-01'),
('EMP002', 'Jane', 'Smith', 'jane.smith@company.com', '555-0102', '2019-03-22', '82000', 'Engineering', 'Tech Lead', 'EMP010', '456 Oak Ave', 'Los Angeles', 'CA', '90001', '4.8', '2021-12-01'),
('EMP003', 'Bob', 'Johnson', 'bob.johnson@company.com', '555-0103', '2021-07-10', '68000', 'Marketing', 'Marketing Specialist', 'EMP011', '789 Pine Rd', 'Chicago', 'IL', '60601', '4.2', '2023-01-15'),
('EMP004', 'Alice', 'Williams', 'alice.williams@company.com', '555-0104', '2018-11-05', '95000', 'Finance', 'Finance Manager', 'EMP012', '321 Elm St', 'Houston', 'TX', '77001', '4.7', '2020-03-01'),
('EMP005', 'Charlie', 'Brown', 'charlie.brown@company.com', '555-0105', '2022-02-18', '55000', 'Sales', 'Sales Representative', 'EMP013', '654 Maple Dr', 'Phoenix', 'AZ', '85001', '3.9', NULL),
('EMP006', 'Diana', 'Prince', 'diana.prince@company.com', '555-0106', '2020-09-30', '78000', 'Engineering', 'Developer', 'EMP002', '987 Cedar Ln', 'Philadelphia', 'PA', '19101', '4.3', '2023-05-01'),
('EMP007', 'Edward', 'Norton', 'edward.norton@company.com', '555-0107', '2021-01-12', '72000', 'HR', 'HR Specialist', 'EMP014', '147 Birch Blvd', 'San Antonio', 'TX', '78201', '4.0', '2023-08-01'),
('EMP008', 'Fiona', 'Apple', 'fiona.apple@company.com', '555-0108', '2019-05-20', '88000', 'Engineering', 'Senior Developer', 'EMP002', '258 Spruce Way', 'San Diego', 'CA', '92101', '4.6', '2022-09-01'),
('EMP009', 'George', 'Lucas', 'george.lucas@company.com', '555-0109', '2022-08-14', '62000', 'Marketing', 'Content Writer', 'EMP011', '369 Fir Ct', 'Dallas', 'TX', '75201', '3.8', NULL),
('EMP010', 'Hannah', 'Montana', 'hannah.montana@company.com', '555-0110', '2015-06-01', '120000', 'Engineering', 'Engineering Director', NULL, '741 Redwood Pl', 'San Jose', 'CA', '95101', '4.9', '2019-01-01'),

-- Duplicate entries (same emp_id)
('EMP001', 'John', 'Doe', 'john.doe@company.com', '555-0101', '2020-01-15', '75000', 'Engineering', 'Senior Developer', 'EMP010', '123 Main St', 'New York', 'NY', '10001', '4.5', '2022-06-01'),
('EMP002', 'Jane', 'Smith', 'jane.smith@company.com', '555-0102', '2019-03-22', '82000', 'Engineering', 'Tech Lead', 'EMP010', '456 Oak Ave', 'Los Angeles', 'CA', '90001', '4.8', '2021-12-01'),

-- Inconsistent email formats
('EMP011', 'Ian', 'McKellen', 'IAN.MCKELLEN@COMPANY.COM', '555-0111', '2018-09-15', '90000', 'Marketing', 'Marketing Director', 'EMP012', '852 Willow Dr', 'Austin', 'TX', '73301', '4.5', '2020-06-01'),
('EMP012', 'Julia', 'Roberts', 'julia.roberts@company.com', '555-0112', '2017-02-28', '105000', 'Finance', 'Finance Director', NULL, '963 Poplar Ave', 'Jacksonville', 'FL', '32201', '4.8', '2019-03-01'),

-- Missing values
('EMP013', 'Kevin', 'Costner', NULL, '555-0113', '2019-10-10', '85000', 'Sales', 'Sales Director', 'EMP012', '159 Aspen St', 'Fort Worth', 'TX', '76101', '4.4', '2021-07-01'),
('EMP014', 'Laura', 'Dern', 'laura.dern@company.com', NULL, '2016-04-12', '98000', 'HR', 'HR Director', NULL, '357 Beech Rd', 'Columbus', 'OH', '43201', '4.7', '2018-01-01'),
('EMP015', 'Michael', 'Jordan', 'michael.jordan@company.com', '555-0115', NULL, '60000', 'Engineering', 'Junior Developer', 'EMP002', '486 Dogwood Ln', 'Charlotte', 'NC', '28201', '3.5', NULL),

-- Inconsistent phone formats
('EMP016', 'Nancy', 'Wilson', 'nancy.wilson@company.com', '(555) 0116', '2020-12-01', '70000', 'Engineering', 'Developer', 'EMP002', '753 Spruce St', 'Seattle', 'WA', '98101', '4.1', '2023-02-01'),
('EMP017', 'Oscar', 'Isaac', 'oscar.isaac@company.com', '555.0117', '2021-06-18', '67000', 'Marketing', 'SEO Specialist', 'EMP011', '864 Cedar Ave', 'Denver', 'CO', '80201', '3.9', NULL),
('EMP018', 'Penelope', 'Cruz', 'penelope.cruz@company.com', '+1-555-0118', '2022-03-25', '58000', 'Sales', 'Account Manager', 'EMP013', '975 Pine Blvd', 'Miami', 'FL', '33101', '4.0', NULL),

-- Salary as text with symbols
('EMP019', 'Quentin', 'Tarantino', 'quentin.t@company.com', '555-0119', '2019-08-30', '$92,000', 'Engineering', 'Senior Architect', 'EMP010', '1086 Oak Dr', 'Portland', 'OR', '97201', '4.6', '2022-04-01'),
('EMP020', 'Rachel', 'McAdams', 'rachel.mcadams@company.com', '555-0120', '2020-04-17', '87,500.00', 'Finance', 'Senior Analyst', 'EMP012', '2197 Maple Ct', 'Boston', 'MA', '02101', '4.3', '2023-01-01'),

-- Inconsistent date formats
('EMP021', 'Samuel', 'Jackson', 'samuel.jackson@company.com', '555-0121', '01/15/2021', '73000', 'Engineering', 'DevOps Engineer', 'EMP002', '3308 Elm St', 'Atlanta', 'GA', '30301', '4.2', '06/15/2023'),
('EMP022', 'Tom', 'Hanks', 'tom.hanks@company.com', '555-0122', '15-03-2020', '79000', 'HR', 'Recruiter', 'EMP014', '4419 Cedar Rd', 'Nashville', 'TN', '37201', '4.1', '15-09-2022'),
('EMP023', 'Uma', 'Thurman', 'uma.thurman@company.com', '555-0123', '2022.07.22', '65000', 'Marketing', 'Social Media Manager', 'EMP011', '5520 Birch Ln', 'Las Vegas', 'NV', '89101', '3.7', '2023.11.01'),

-- Outlier salary
('EMP024', 'Vincent', 'Vaughn', 'vincent.vaughn@company.com', '555-0124', '2023-01-10', '1500000', 'Engineering', 'Intern', 'EMP002', '6631 Spruce Ave', 'Minneapolis', 'MN', '55401', '3.0', NULL),

-- Trailing/leading spaces in text fields
('EMP025', '  Wendy  ', '  Williams  ', 'wendy.williams@company.com', '555-0125', '2021-11-05', '71000', '  Engineering  ', '  Developer  ', 'EMP002', '7742 Fir St', '  Detroit  ', 'MI', '48201', '4.0', '2023-07-01'),

-- Invalid zip codes
('EMP026', 'Xavier', 'Bardem', 'xavier.bardem@company.com', '555-0126', '2020-02-28', '76000', 'Finance', 'Accountant', 'EMP012', '8853 Oak Blvd', 'Phoenix', 'AZ', '850001', '4.2', '2023-03-01'),
('EMP027', 'Yvonne', 'Strahovski', 'yvonne.strahovski@company.com', '555-0127', '2022-06-14', '69000', 'Sales', 'Sales Rep', 'EMP013', '9964 Pine Dr', 'Seattle', 'WA', '9810', '3.8', NULL),

-- Invalid performance ratings (out of range)
('EMP028', 'Zachary', 'Levi', 'zachary.levi@company.com', '555-0128', '2019-12-01', '84000', 'Engineering', 'QA Engineer', 'EMP002', '101075 Maple Way', 'San Francisco', 'CA', '94101', '6.0', '2022-08-01'),
('EMP029', 'Amy', 'Adams', 'amy.adams@company.com', '555-0129', '2021-04-18', '77000', 'Marketing', 'Brand Manager', 'EMP011', '11216 Cedar Ct', 'San Francisco', 'CA', '94102', '-1', '2023-05-01'),

-- Future dates
('EMP030', 'Bradley', 'Cooper', 'bradley.cooper@company.com', '555-0130', '2025-01-01', '72000', 'HR', 'Benefits Specialist', 'EMP014', '12325 Birch Ave', 'San Francisco', 'CA', '94103', '4.1', '2024-12-01');