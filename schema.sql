-- PostgreSQL Schema for TripBook Application

-- Drop tables if they exist (for clean initialization)
DROP VIEW IF EXISTS vw_user_tickets_detailed CASCADE;
DROP VIEW IF EXISTS vw_trips_detailed CASCADE;

DROP TABLE IF EXISTS Financial_Transaction CASCADE;
DROP TABLE IF EXISTS Payment CASCADE;
DROP TABLE IF EXISTS Ticket CASCADE;
DROP TABLE IF EXISTS Reservation CASCADE;
DROP TABLE IF EXISTS Wallet CASCADE;
DROP TABLE IF EXISTS Users CASCADE;
DROP TABLE IF EXISTS Trip_Seat CASCADE;
DROP TABLE IF EXISTS Seat CASCADE;
DROP TABLE IF EXISTS Trip CASCADE;
DROP TABLE IF EXISTS Route CASCADE;
DROP TABLE IF EXISTS Vehicle CASCADE;
DROP TABLE IF EXISTS Company CASCADE;
DROP TABLE IF EXISTS Station CASCADE;
DROP TABLE IF EXISTS City CASCADE;

-- 1. Tables Creation

-- 1.1 City
CREATE TABLE City (
    city_id SERIAL PRIMARY KEY,
    city_name VARCHAR(100) NOT NULL,
    state_name VARCHAR(100) NULL,
    country_name VARCHAR(100) NOT NULL
);

-- 1.2 Station
CREATE TABLE Station (
    station_id SERIAL PRIMARY KEY,
    station_name VARCHAR(100) NOT NULL,
    city_id INT NOT NULL REFERENCES City(city_id) ON DELETE CASCADE,
    station_type VARCHAR(50) NOT NULL,
    address VARCHAR(300) NULL
);

-- 1.3 Company
CREATE TABLE Company (
    company_id SERIAL PRIMARY KEY,
    company_name VARCHAR(150) NOT NULL,
    company_type VARCHAR(50) NOT NULL,
    support_phone VARCHAR(20) NULL,
    support_email VARCHAR(255) NULL
);

-- 1.4 Vehicle
CREATE TABLE Vehicle (
    vehicle_id SERIAL PRIMARY KEY,
    company_id INT NOT NULL REFERENCES Company(company_id) ON DELETE CASCADE,
    vehicle_code VARCHAR(50) NOT NULL UNIQUE,
    vehicle_type VARCHAR(50) NOT NULL,
    model_name VARCHAR(100) NULL,
    capacity INT NOT NULL CHECK (capacity > 0),
    CONSTRAINT uq_vehicle_company UNIQUE (vehicle_id, company_id)
);

-- 1.5 Route
CREATE TABLE Route (
    route_id SERIAL PRIMARY KEY,
    origin_station_id INT NOT NULL REFERENCES Station(station_id) ON DELETE RESTRICT,
    destination_station_id INT NOT NULL REFERENCES Station(station_id) ON DELETE RESTRICT,
    distance_km DECIMAL(10,2) NULL CHECK (distance_km IS NULL OR distance_km >= 0),
    estimated_duration INT NULL CHECK (estimated_duration IS NULL OR estimated_duration > 0),
    CONSTRAINT ck_route_different_stations CHECK (origin_station_id <> destination_station_id)
);

-- 1.6 Trip
CREATE TABLE Trip (
    trip_id SERIAL PRIMARY KEY,
    company_id INT NOT NULL,
    vehicle_id INT NOT NULL,
    route_id INT NOT NULL REFERENCES Route(route_id) ON DELETE RESTRICT,
    departure_datetime TIMESTAMP NOT NULL,
    arrival_datetime TIMESTAMP NOT NULL,
    base_price DECIMAL(12,2) NOT NULL CHECK (base_price >= 0),
    status VARCHAR(30) NOT NULL, -- 'Scheduled', 'Cancelled', 'Completed'
    CONSTRAINT fk_trip_company FOREIGN KEY (company_id) REFERENCES Company(company_id) ON DELETE CASCADE,
    CONSTRAINT fk_trip_vehicle FOREIGN KEY (vehicle_id) REFERENCES Vehicle(vehicle_id) ON DELETE RESTRICT,
    CONSTRAINT fk_trip_vehicle_company FOREIGN KEY (vehicle_id, company_id) REFERENCES Vehicle(vehicle_id, company_id) ON DELETE RESTRICT,
    CONSTRAINT ck_trip_datetime CHECK (arrival_datetime > departure_datetime)
);

-- 1.7 Seat
CREATE TABLE Seat (
    seat_id SERIAL PRIMARY KEY,
    vehicle_id INT NOT NULL REFERENCES Vehicle(vehicle_id) ON DELETE CASCADE,
    seat_number VARCHAR(20) NOT NULL,
    seat_class VARCHAR(50) NULL,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    CONSTRAINT uq_seat_vehicle_number UNIQUE (vehicle_id, seat_number)
);

-- 1.8 Trip_Seat (Bridge Entity for Seat Booking Status)
CREATE TABLE Trip_Seat (
    trip_id INT NOT NULL REFERENCES Trip(trip_id) ON DELETE CASCADE,
    seat_id INT NOT NULL REFERENCES Seat(seat_id) ON DELETE CASCADE,
    seat_status VARCHAR(30) NOT NULL, -- 'Available', 'Reserved', 'Sold'
    PRIMARY KEY (trip_id, seat_id)
);

-- 1.9 Users
CREATE TABLE Users (
    user_id SERIAL PRIMARY KEY,
    first_name VARCHAR(100) NOT NULL,
    last_name VARCHAR(100) NOT NULL,
    national_code VARCHAR(20) NOT NULL UNIQUE,
    phone VARCHAR(20) NOT NULL UNIQUE,
    email VARCHAR(255) NOT NULL UNIQUE,
    password_hash VARCHAR(255) NOT NULL,
    birth_date DATE NULL,
    gender VARCHAR(20) NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    status VARCHAR(30) NOT NULL, -- 'Active', 'Suspended'
    role VARCHAR(30) NOT NULL DEFAULT 'customer' -- 'customer', 'admin'
);

-- 1.10 Wallet
CREATE TABLE Wallet (
    wallet_id SERIAL PRIMARY KEY,
    user_id INT NOT NULL UNIQUE REFERENCES Users(user_id) ON DELETE CASCADE,
    balance DECIMAL(12,2) NOT NULL DEFAULT 0 CHECK (balance >= 0),
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    status VARCHAR(30) NOT NULL -- 'Active', 'Suspended'
);

-- 1.11 Reservation
CREATE TABLE Reservation (
    reservation_id SERIAL PRIMARY KEY,
    user_id INT NOT NULL REFERENCES Users(user_id) ON DELETE CASCADE,
    trip_id INT NOT NULL REFERENCES Trip(trip_id) ON DELETE RESTRICT,
    reservation_datetime TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    total_amount DECIMAL(12,2) NOT NULL CHECK (total_amount >= 0),
    status VARCHAR(30) NOT NULL, -- 'Pending', 'Paid', 'Cancelled'
    expires_at TIMESTAMP NULL,
    CONSTRAINT uq_reservation_trip UNIQUE (reservation_id, trip_id),
    CONSTRAINT ck_reservation_expire CHECK (expires_at IS NULL OR expires_at > reservation_datetime)
);

-- 1.12 Ticket
CREATE TABLE Ticket (
    ticket_id SERIAL PRIMARY KEY,
    reservation_id INT NOT NULL,
    trip_id INT NOT NULL,
    seat_id INT NOT NULL,
    passenger_first_name VARCHAR(100) NOT NULL,
    passenger_last_name VARCHAR(100) NOT NULL,
    passenger_national_code VARCHAR(20) NOT NULL,
    final_price DECIMAL(12,2) NOT NULL CHECK (final_price >= 0),
    issued_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    ticket_status VARCHAR(30) NOT NULL, -- 'Active', 'Cancelled'
    CONSTRAINT fk_ticket_reservation_trip FOREIGN KEY (reservation_id, trip_id) REFERENCES Reservation(reservation_id, trip_id) ON DELETE CASCADE,
    CONSTRAINT fk_ticket_trip_seat FOREIGN KEY (trip_id, seat_id) REFERENCES Trip_Seat(trip_id, seat_id) ON DELETE RESTRICT,
    CONSTRAINT uq_ticket_trip_seat UNIQUE (trip_id, seat_id)
);

-- 1.13 Payment
CREATE TABLE Payment (
    payment_id SERIAL PRIMARY KEY,
    reservation_id INT NOT NULL REFERENCES Reservation(reservation_id) ON DELETE CASCADE,
    wallet_id INT NULL REFERENCES Wallet(wallet_id) ON DELETE CASCADE,
    payment_method VARCHAR(50) NOT NULL, -- 'Wallet', 'Gateway'
    amount DECIMAL(12,2) NOT NULL CHECK (amount > 0),
    payment_datetime TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    payment_status VARCHAR(30) NOT NULL -- 'Successful', 'Failed'
);

-- 1.14 Financial_Transaction
CREATE TABLE Financial_Transaction (
    transaction_id SERIAL PRIMARY KEY,
    payment_id INT NULL REFERENCES Payment(payment_id) ON DELETE CASCADE,
    wallet_id INT NULL REFERENCES Wallet(wallet_id) ON DELETE CASCADE,
    transaction_type VARCHAR(50) NOT NULL, -- 'Deposit', 'Withdrawal', 'Refund'
    amount DECIMAL(12,2) NOT NULL CHECK (amount > 0),
    transaction_datetime TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    reference_code VARCHAR(100) NOT NULL UNIQUE,
    status VARCHAR(30) NOT NULL, -- 'Completed', 'Failed'
    description VARCHAR(500) NULL,
    CONSTRAINT ck_financial_transaction_source CHECK (payment_id IS NOT NULL OR wallet_id IS NOT NULL)
);

-- 2. Database Views

-- 2.1 Detailed Trip View (joins cities, stations, company, vehicle, and calculates active seat counts)
CREATE OR REPLACE VIEW vw_trips_detailed AS
SELECT 
    t.trip_id,
    t.company_id,
    c.company_name,
    c.company_type,
    t.vehicle_id,
    v.vehicle_code,
    v.vehicle_type,
    v.model_name,
    t.route_id,
    s_orig.station_name AS origin_station_name,
    c_orig.city_name AS origin_city_name,
    s_dest.station_name AS destination_station_name,
    c_dest.city_name AS destination_city_name,
    t.departure_datetime,
    t.arrival_datetime,
    t.base_price,
    t.status,
    (SELECT COUNT(*) FROM Trip_Seat ts WHERE ts.trip_id = t.trip_id AND ts.seat_status = 'Available') AS available_seats_count,
    v.capacity AS total_seats_count
FROM Trip t
JOIN Company c ON t.company_id = c.company_id
JOIN Vehicle v ON t.vehicle_id = v.vehicle_id
JOIN Route r ON t.route_id = r.route_id
JOIN Station s_orig ON r.origin_station_id = s_orig.station_id
JOIN City c_orig ON s_orig.city_id = c_orig.city_id
JOIN Station s_dest ON r.destination_station_id = s_dest.station_id
JOIN City c_dest ON s_dest.city_id = c_dest.city_id;

-- 2.2 User Tickets Detailed View
CREATE OR REPLACE VIEW vw_user_tickets_detailed AS
SELECT 
    tk.ticket_id,
    tk.reservation_id,
    r.user_id,
    tk.passenger_first_name,
    tk.passenger_last_name,
    tk.passenger_national_code,
    tk.final_price,
    tk.issued_at,
    tk.ticket_status,
    t.trip_id,
    c.company_name,
    v.vehicle_type,
    v.vehicle_code,
    s.seat_number,
    s_orig.station_name AS origin_station_name,
    c_orig.city_name AS origin_city_name,
    s_dest.station_name AS destination_station_name,
    c_dest.city_name AS destination_city_name,
    t.departure_datetime,
    t.arrival_datetime
FROM Ticket tk
JOIN Reservation r ON tk.reservation_id = r.reservation_id
JOIN Trip t ON tk.trip_id = t.trip_id
JOIN Company c ON t.company_id = c.company_id
JOIN Vehicle v ON t.vehicle_id = v.vehicle_id
JOIN Seat s ON tk.seat_id = s.seat_id
JOIN Route rt ON t.route_id = rt.route_id
JOIN Station s_orig ON rt.origin_station_id = s_orig.station_id
JOIN City c_orig ON s_orig.city_id = c_orig.city_id
JOIN Station s_dest ON rt.destination_station_id = s_dest.station_id
JOIN City c_dest ON s_dest.city_id = c_dest.city_id;


-- 3. Database Triggers and Functions

-- 3.1 Trigger on Users Table: Auto-create Wallet
CREATE OR REPLACE FUNCTION fn_trg_create_user_wallet()
RETURNS TRIGGER AS $$
BEGIN
    INSERT INTO Wallet (user_id, balance, status)
    VALUES (NEW.user_id, 0.00, 'Active');
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_create_user_wallet
AFTER INSERT ON Users
FOR EACH ROW
EXECUTE FUNCTION fn_trg_create_user_wallet();

-- 3.2 Trigger on Ticket Table: Set Trip_Seat status to 'Sold' on Ticket Insert
CREATE OR REPLACE FUNCTION fn_trg_issue_ticket()
RETURNS TRIGGER AS $$
BEGIN
    UPDATE Trip_Seat
    SET seat_status = 'Sold'
    WHERE trip_id = NEW.trip_id AND seat_id = NEW.seat_id;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_issue_ticket
AFTER INSERT ON Ticket
FOR EACH ROW
EXECUTE FUNCTION fn_trg_issue_ticket();

-- 3.3 Trigger on Reservation Table: Revert Trip_Seat to 'Available' on Cancellation
CREATE OR REPLACE FUNCTION fn_trg_update_reservation()
RETURNS TRIGGER AS $$
BEGIN
    IF NEW.status = 'Cancelled' AND OLD.status <> 'Cancelled' THEN
        -- Revert seat statuses back to Available for all seats linked to this reservation
        UPDATE Trip_Seat ts
        SET seat_status = 'Available'
        FROM Ticket tk
        WHERE tk.reservation_id = NEW.reservation_id 
          AND ts.trip_id = tk.trip_id 
          AND ts.seat_id = tk.seat_id;
          
        -- Also mark tickets as Cancelled
        UPDATE Ticket
        SET ticket_status = 'Cancelled'
        WHERE reservation_id = NEW.reservation_id;
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_update_reservation
AFTER UPDATE ON Reservation
FOR EACH ROW
EXECUTE FUNCTION fn_trg_update_reservation();

-- 3.4 Trigger on Trip Table: Automatically Provision Seats to Trip_Seat on Trip Insert
CREATE OR REPLACE FUNCTION fn_trg_create_trip_seats()
RETURNS TRIGGER AS $$
BEGIN
    INSERT INTO Trip_Seat (trip_id, seat_id, seat_status)
    SELECT NEW.trip_id, seat_id, 'Available'
    FROM Seat
    WHERE vehicle_id = NEW.vehicle_id AND is_active = TRUE;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_create_trip_seats
AFTER INSERT ON Trip
FOR EACH ROW
EXECUTE FUNCTION fn_trg_create_trip_seats();



-- 4. Stored Procedures and Advanced Database Logic

-- 4.1 Stored Procedure: Reserve Seats
-- Returns the created reservation_id
CREATE OR REPLACE FUNCTION sp_reserve_seats(
    p_user_id INT,
    p_trip_id INT,
    p_seat_ids INT[],
    p_total_amount DECIMAL
) RETURNS INT AS $$
DECLARE
    v_reservation_id INT;
    v_seat_id INT;
    v_status VARCHAR(30);
BEGIN
    -- Ensure all chosen seats are available for booking
    FOREACH v_seat_id IN ARRAY p_seat_ids LOOP
        SELECT seat_status INTO v_status
        FROM Trip_Seat
        WHERE trip_id = p_trip_id AND seat_id = v_seat_id;
        
        IF NOT FOUND OR v_status <> 'Available' THEN
            RAISE EXCEPTION 'Seat % is not available for trip %', v_seat_id, p_trip_id;
        END IF;
    END LOOP;

    -- Create reservation record
    INSERT INTO Reservation (user_id, trip_id, total_amount, status, expires_at)
    VALUES (p_user_id, p_trip_id, p_total_amount, 'Pending', CURRENT_TIMESTAMP + INTERVAL '15 minutes')
    RETURNING reservation_id INTO v_reservation_id;

    -- Set seats temporary status to Reserved
    FOREACH v_seat_id IN ARRAY p_seat_ids LOOP
        UPDATE Trip_Seat
        SET seat_status = 'Reserved'
        WHERE trip_id = p_trip_id AND seat_id = v_seat_id;
    END LOOP;

    RETURN v_reservation_id;
END;
$$ LANGUAGE plpgsql;

-- 4.2 Stored Procedure: Pay Reservation using Wallet
-- Returns true on success, raises exception on failure
CREATE OR REPLACE FUNCTION sp_pay_reservation(
    p_reservation_id INT,
    p_wallet_id INT,
    p_passenger_first_names VARCHAR[],
    p_passenger_last_names VARCHAR[],
    p_passenger_national_codes VARCHAR[],
    p_seat_ids INT[]
) RETURNS BOOLEAN AS $$
DECLARE
    v_user_id INT;
    v_trip_id INT;
    v_total_amount DECIMAL;
    v_balance DECIMAL;
    v_status VARCHAR(30);
    v_payment_id INT;
    v_ref_code VARCHAR(100);
    i INT;
BEGIN
    -- 1. Check reservation existence and status
    SELECT user_id, trip_id, total_amount, status INTO v_user_id, v_trip_id, v_total_amount, v_status
    FROM Reservation
    WHERE reservation_id = p_reservation_id FOR UPDATE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'Reservation % not found', p_reservation_id;
    END IF;

    IF v_status <> 'Pending' THEN
        RAISE EXCEPTION 'Reservation is not pending, current status is %', v_status;
    END IF;

    -- 2. Verify wallet belongs to the user and has sufficient balance
    SELECT balance INTO v_balance
    FROM Wallet
    WHERE wallet_id = p_wallet_id AND user_id = v_user_id FOR UPDATE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'Wallet % not found or does not belong to user %', p_wallet_id, v_user_id;
    END IF;

    IF v_balance < v_total_amount THEN
        RAISE EXCEPTION 'Insufficient wallet balance. Required %, Available %', v_total_amount, v_balance;
    END IF;

    -- 3. Deduct balance from Wallet
    UPDATE Wallet
    SET balance = balance - v_total_amount
    WHERE wallet_id = p_wallet_id;

    -- 4. Insert Payment record
    INSERT INTO Payment (reservation_id, wallet_id, payment_method, amount, payment_status)
    VALUES (p_reservation_id, p_wallet_id, 'Wallet', v_total_amount, 'Successful')
    RETURNING payment_id INTO v_payment_id;

    -- 5. Insert Financial_Transaction record
    v_ref_code := 'TXN-WLT-' || p_reservation_id || '-' || EXTRACT(EPOCH FROM NOW())::INT;
    INSERT INTO Financial_Transaction (payment_id, wallet_id, transaction_type, amount, reference_code, status, description)
    VALUES (v_payment_id, p_wallet_id, 'Withdrawal', v_total_amount, v_ref_code, 'Completed', 'Payment for reservation #' || p_reservation_id);

    -- 6. Update Reservation status to Paid
    UPDATE Reservation
    SET status = 'Paid'
    WHERE reservation_id = p_reservation_id;

    -- 7. Generate Ticket and update Trip_Seat status for each passenger (via trigger)
    FOR i IN 1..array_length(p_seat_ids, 1) LOOP
        INSERT INTO Ticket (
            reservation_id, 
            trip_id, 
            seat_id, 
            passenger_first_name, 
            passenger_last_name, 
            passenger_national_code, 
            final_price, 
            ticket_status
        )
        VALUES (
            p_reservation_id,
            v_trip_id,
            p_seat_ids[i],
            p_passenger_first_names[i],
            p_passenger_last_names[i],
            p_passenger_national_codes[i],
            (v_total_amount / array_length(p_seat_ids, 1)),
            'Active'
        );
    END LOOP;

    RETURN TRUE;
END;
$$ LANGUAGE plpgsql;

-- 4.3 Stored Procedure: Cancel Reservation
CREATE OR REPLACE FUNCTION sp_cancel_reservation(
    p_reservation_id INT
) RETURNS BOOLEAN AS $$
DECLARE
    v_status VARCHAR(30);
    v_trip_id INT;
    v_seat_id INT;
    v_wallet_id INT;
    v_total_amount DECIMAL;
    v_payment_id INT;
    v_ref_code VARCHAR(100);
BEGIN
    SELECT status, trip_id, total_amount, user_id INTO v_status, v_trip_id, v_total_amount, v_wallet_id
    FROM Reservation
    WHERE reservation_id = p_reservation_id FOR UPDATE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'Reservation % not found', p_reservation_id;
    END IF;

    IF v_status = 'Cancelled' THEN
        RETURN TRUE;
    END IF;

    -- Resolve wallet ID for refund if it was Paid
    IF v_status = 'Paid' THEN
        SELECT wallet_id, payment_id INTO v_wallet_id, v_payment_id
        FROM Payment
        WHERE reservation_id = p_reservation_id AND payment_status = 'Successful'
        LIMIT 1;

        -- Process Wallet refund
        IF v_wallet_id IS NOT NULL THEN
            UPDATE Wallet
            SET balance = balance + v_total_amount
            WHERE wallet_id = v_wallet_id;

            v_ref_code := 'REF-WLT-' || p_reservation_id || '-' || EXTRACT(EPOCH FROM NOW())::INT;
            INSERT INTO Financial_Transaction (payment_id, wallet_id, transaction_type, amount, reference_code, status, description)
            VALUES (v_payment_id, v_wallet_id, 'Refund', v_total_amount, v_ref_code, 'Completed', 'Refund for cancelled reservation #' || p_reservation_id);
        END IF;
    ELSIF v_status = 'Pending' THEN
        -- If it was only Pending, we need to revert the seats to Available manually
        -- because the cancel trigger joins on Ticket which doesn't exist for Pending reservations
        FOR v_seat_id IN (
            SELECT seat_id 
            FROM Trip_Seat 
            WHERE trip_id = v_trip_id AND seat_status = 'Reserved'
        ) LOOP
            UPDATE Trip_Seat
            SET seat_status = 'Available'
            WHERE trip_id = v_trip_id AND seat_id = v_seat_id;
        END LOOP;
    END IF;

    -- Update reservation status (this fires trg_update_reservation if status becomes Cancelled)
    UPDATE Reservation
    SET status = 'Cancelled'
    WHERE reservation_id = p_reservation_id;

    RETURN TRUE;
END;
$$ LANGUAGE plpgsql;

-- 4.4 Stored Procedure: Add balance to Wallet
CREATE OR REPLACE FUNCTION sp_deposit_to_wallet(
    p_user_id INT,
    p_amount DECIMAL,
    p_ref_code VARCHAR
) RETURNS BOOLEAN AS $$
DECLARE
    v_wallet_id INT;
BEGIN
    SELECT wallet_id INTO v_wallet_id FROM Wallet WHERE user_id = p_user_id;
    
    IF NOT FOUND THEN
        RAISE EXCEPTION 'Wallet for user % not found', p_user_id;
    END IF;

    -- Add balance
    UPDATE Wallet
    SET balance = balance + p_amount
    WHERE wallet_id = v_wallet_id;

    -- Log transaction
    INSERT INTO Financial_Transaction (wallet_id, transaction_type, amount, reference_code, status, description)
    VALUES (v_wallet_id, 'Deposit', p_amount, p_ref_code, 'Completed', 'Direct wallet deposit');

    RETURN TRUE;
END;
$$ LANGUAGE plpgsql;

-- 4.5 Function using Temporary Table: Sales Report
CREATE OR REPLACE FUNCTION fn_generate_sales_report(
    p_start_date TIMESTAMP,
    p_end_date TIMESTAMP
)
RETURNS TABLE (
    company_name VARCHAR,
    total_trips INT,
    tickets_sold INT,
    total_revenue DECIMAL
) AS $$
BEGIN
    -- Create temporary table to gather metrics
    CREATE TEMP TABLE temp_sales_summary (
        comp_id INT,
        trip_count INT,
        tix_sold INT,
        revenue DECIMAL
    ) ON COMMIT DROP;

    -- Insert aggregated data into temporary table
    INSERT INTO temp_sales_summary
    SELECT 
        t.company_id, 
        COUNT(DISTINCT t.trip_id) AS trip_count, 
        COUNT(tk.ticket_id) AS tix_sold, 
        COALESCE(SUM(tk.final_price), 0) AS revenue
    FROM Trip t
    LEFT JOIN Ticket tk ON t.trip_id = tk.trip_id AND tk.ticket_status = 'Active'
    WHERE t.departure_datetime BETWEEN p_start_date AND p_end_date
    GROUP BY t.company_id;

    -- Return query joining temporary table with Company
    RETURN QUERY
    SELECT 
        c.company_name::VARCHAR, 
        COALESCE(tmp.trip_count, 0)::INT, 
        COALESCE(tmp.tix_sold, 0)::INT, 
        COALESCE(tmp.revenue, 0)::DECIMAL
    FROM Company c
    LEFT JOIN temp_sales_summary tmp ON c.company_id = tmp.comp_id;
END;
$$ LANGUAGE plpgsql;
