import os
from datetime import datetime
from functools import wraps
from flask import Flask, render_template, request, redirect, url_for, flash, session, jsonify, send_file
from werkzeug.security import generate_password_hash, check_password_hash
from db import get_db_connection, execute_query, init_db, seed_db, backup_db, restore_db

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "tripbook_super_secret_session_key_98765")

# Whitelisted tables for dynamic CRUD to prevent SQL injection
WHITELISTED_TABLES = [
    'City', 'Station', 'Company', 'Vehicle', 'Route', 'Trip', 'Seat', 'Trip_Seat', 'Users', 'Wallet', 'Reservation', 'Ticket', 'Payment', 'Financial_Transaction'
]

PK_MAP = {
    'City': 'city_id',
    'Station': 'station_id',
    'Company': 'company_id',
    'Vehicle': 'vehicle_id',
    'Route': 'route_id',
    'Trip': 'trip_id',
    'Seat': 'seat_id',
    'Trip_Seat': ('trip_id', 'seat_id'),
    'Users': 'user_id',
    'Wallet': 'wallet_id',
    'Reservation': 'reservation_id',
    'Ticket': 'ticket_id',
    'Payment': 'payment_id',
    'Financial_Transaction': 'transaction_id'
}

# 1. Helper Decorators

def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            flash('لطفاً ابتدا وارد حساب کاربری خود شوید.', 'danger')
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated_function

def admin_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session or session.get('role') != 'admin':
            flash('شما دسترسی به این بخش را ندارید.', 'danger')
            return redirect(url_for('home'))
        return f(*args, **kwargs)
    return decorated_function

# 2. General Passenger Routes

@app.route('/')
def index():
    if 'user_id' in session:
        return redirect(url_for('home'))
    return render_template('landing.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    if 'user_id' in session:
        return redirect(url_for('home'))
        
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')
        
        # Check user by email or phone
        user = execute_query(
            "SELECT * FROM Users WHERE email = %s OR phone = %s LIMIT 1;",
            (username, username),
            fetch='one'
        )
        
        if user and check_password_hash(user['password_hash'], password):
            if user['status'] != 'Active':
                flash('حساب کاربری شما تعلیق شده است.', 'danger')
                return redirect(url_for('login'))
                
            session['user_id'] = user['user_id']
            session['role'] = user['role']
            session['email'] = user['email']
            session['first_name'] = user['first_name']
            session['last_name'] = user['last_name']
            
            flash(f"خوش آمدید، {user['first_name']}!", 'success')
            return redirect(url_for('home'))
        else:
            flash('ایمیل/شماره موبایل یا رمز عبور اشتباه است.', 'danger')
            
    return render_template('login.html')

@app.route('/register', methods=['GET', 'POST'])
def register():
    if 'user_id' in session:
        return redirect(url_for('home'))
        
    if request.method == 'POST':
        first_name = request.form.get('first_name')
        last_name = request.form.get('last_name')
        national_code = request.form.get('national_code')
        phone = request.form.get('phone')
        email = request.form.get('email')
        password = request.form.get('password')
        birth_date = request.form.get('birth_date')
        gender = request.form.get('gender')
        
        # Convert Jalali-like string to YYYY-MM-DD
        if '/' in birth_date:
            parts = birth_date.split('/')
            # Simple conversion helper for jalali formatting to Gregorian strings
            # If the user inputted fa numbers, replace them
            fa_to_en = str.maketrans("۰۱۲۳۴۵۶۷۸۹", "0123456789")
            y = int(parts[0].translate(fa_to_en))
            m = int(parts[1].translate(fa_to_en))
            d = int(parts[2].translate(fa_to_en))
            # Just store as gregorian-format date
            # Since standard Jalali 1384 corresponds to 2005 roughly
            if y < 1500:
                y = y + 621  # Quick offset
            birth_date = f"{y:04d}-{m:02d}-{d:02d}"

        # Check existing
        existing = execute_query(
            "SELECT 1 FROM Users WHERE email = %s OR phone = %s OR national_code = %s LIMIT 1;",
            (email, phone, national_code),
            fetch='one'
        )
        if existing:
            flash('کاربری با این ایمیل، شماره تلفن یا کد ملی قبلاً ثبت شده است.', 'danger')
            return redirect(url_for('register'))
            
        password_hash = generate_password_hash(password, method='pbkdf2:sha256')
        
        try:
            # Users insertion automatically creates a Wallet (via trigger)
            execute_query("""
                INSERT INTO Users (first_name, last_name, national_code, phone, email, password_hash, birth_date, gender, status, role)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, 'Active', 'customer');
            """, (first_name, last_name, national_code, phone, email, password_hash, birth_date, gender))
            
            flash('ثبت‌نام شما با موفقیت انجام شد. اکنون وارد شوید.', 'success')
            return redirect(url_for('login'))
        except Exception as e:
            flash(f"خطا در ثبت‌نام: {str(e)}", 'danger')
            
    return render_template('register.html')

@app.route('/logout')
def logout():
    session.clear()
    flash('شما با موفقیت خارج شدید.', 'success')
    return redirect(url_for('index'))

@app.route('/home')
@login_required
def home():
    origin = request.args.get('origin', '').strip()
    destination = request.args.get('destination', '').strip()
    date = request.args.get('date', '').strip()
    v_type = request.args.get('type', 'همه')
    
    # Query trips from detailed view
    query = "SELECT * FROM vw_trips_detailed WHERE status = 'Scheduled'"
    params = []
    
    if origin:
        query += " AND (origin_city_name ILIKE %s OR origin_station_name ILIKE %s)"
        params.extend([f"%{origin}%", f"%{origin}%"])
        
    if destination:
        query += " AND (destination_city_name ILIKE %s OR destination_station_name ILIKE %s)"
        params.extend([f"%{destination}%", f"%{destination}%"])
        
    if v_type and v_type != 'همه':
        query += " AND vehicle_type = %s"
        params.append(v_type)
        
    query += " ORDER BY departure_datetime ASC;"
    
    trips = execute_query(query, tuple(params), fetch='all')
    
    # Convert dates to datetime objects if returned as strings
    for trip in trips:
        if isinstance(trip['departure_datetime'], str):
            trip['departure_datetime'] = datetime.strptime(trip['departure_datetime'], '%Y-%m-%d %H:%M:%S')
        if isinstance(trip['arrival_datetime'], str):
            trip['arrival_datetime'] = datetime.strptime(trip['arrival_datetime'], '%Y-%m-%d %H:%M:%S')

    return render_template('home.html', trips=trips, active_page='home')

@app.route('/api/trip/<int:trip_id>/seats')
@login_required
def get_trip_seats(trip_id):
    seats = execute_query("""
        SELECT s.seat_id, s.seat_number, s.seat_class, ts.seat_status
        FROM Trip_Seat ts
        JOIN Seat s ON ts.seat_id = s.seat_id
        WHERE ts.trip_id = %s
        ORDER BY s.seat_id;
    """, (trip_id,), fetch='all')
    return jsonify(seats)

@app.route('/reserve', methods=['POST'])
@login_required
def reserve():
    user_id = session['user_id']
    trip_id = int(request.form.get('trip_id'))
    seat_ids_str = request.form.get('seat_ids', '')
    
    if not seat_ids_str:
        flash('هیچ صندلی انتخاب نشده است.', 'danger')
        return redirect(url_for('home'))
        
    seat_ids = [int(sid) for sid in seat_ids_str.split(',') if sid.strip()]
    
    # Fetch base price
    trip = execute_query("SELECT base_price FROM Trip WHERE trip_id = %s;", (trip_id,), fetch='one')
    if not trip:
        flash('سفر یافت نشد.', 'danger')
        return redirect(url_for('home'))
        
    base_price = trip['base_price']
    total_amount = len(seat_ids) * base_price
    
    # Run seat booking stored procedure inside try-except
    try:
        res_id = execute_query(
            "SELECT sp_reserve_seats(%s, %s, %s, %s) AS res_id;",
            (user_id, trip_id, seat_ids, total_amount),
            fetch='one'
        )['res_id']
        
        # Save passenger details in session temporarily
        passengers = []
        for sid in seat_ids:
            fn = request.form.get(f'first_name_{sid}')
            ln = request.form.get(f'last_name_{sid}')
            nc = request.form.get(f'national_code_{sid}')
            passengers.append({
                'seat_id': sid,
                'first_name': fn,
                'last_name': ln,
                'national_code': nc
            })
            
        session[f'passengers_{res_id}'] = passengers
        
        flash('صندلی‌ها به مدت ۱۵ دقیقه به طور موقت رزرو شدند. لطفاً فاکتور را پرداخت کنید.', 'success')
        return redirect(url_for('checkout', reservation_id=res_id))
    except Exception as e:
        flash(f"خطا در فرآیند رزرو صندلی: {str(e).split('CONTEXT:')[0]}", 'danger')
        return redirect(url_for('home'))

@app.route('/checkout/<int:reservation_id>')
@login_required
def checkout(reservation_id):
    user_id = session['user_id']
    
    # Query reservation details
    reservation = execute_query("""
        SELECT r.*, t.departure_datetime, t.base_price, c.company_name, v.vehicle_code, v.vehicle_type,
               s_orig.station_name AS origin_station_name, c_orig.city_name AS origin_city_name,
               s_dest.station_name AS destination_station_name, c_dest.city_name AS destination_city_name
        FROM Reservation r
        JOIN Trip t ON r.trip_id = t.trip_id
        JOIN Company c ON t.company_id = c.company_id
        JOIN Vehicle v ON t.vehicle_id = v.vehicle_id
        JOIN Route rt ON t.route_id = rt.route_id
        JOIN Station s_orig ON rt.origin_station_id = s_orig.station_id
        JOIN City c_orig ON s_orig.city_id = c_orig.city_id
        JOIN Station s_dest ON rt.destination_station_id = s_dest.station_id
        JOIN City c_dest ON s_dest.city_id = c_dest.city_id
        WHERE r.reservation_id = %s AND r.user_id = %s AND r.status = 'Pending' LIMIT 1;
    """, (reservation_id, user_id), fetch='one')
    
    if not reservation:
        flash('رزرو منقضی شده یا یافت نشد.', 'danger')
        return redirect(url_for('reservations'))
        
    passengers_session = session.get(f'passengers_{reservation_id}', [])
    if not passengers_session:
        flash('اطلاعات مسافران یافت نشد. لطفاً مجدداً رزرو کنید.', 'danger')
        return redirect(url_for('home'))
        
    # Get seats descriptions
    passengers = []
    for p in passengers_session:
        seat = execute_query("SELECT seat_number FROM Seat WHERE seat_id = %s;", (p['seat_id'],), fetch='one')
        passengers.append({
            **p,
            'seat_number': seat['seat_number'] if seat else ''
        })

    wallet = execute_query("SELECT * FROM Wallet WHERE user_id = %s LIMIT 1;", (user_id,), fetch='one')
    
    # Convert dates to datetime objects if returned as strings
    if isinstance(reservation['departure_datetime'], str):
        reservation['departure_datetime'] = datetime.strptime(reservation['departure_datetime'], '%Y-%m-%d %H:%M:%S')

    return render_template('checkout.html', reservation=reservation, passengers=passengers, wallet=wallet)

@app.route('/checkout/<int:reservation_id>/pay', methods=['POST'])
@login_required
def checkout_pay(reservation_id):
    user_id = session['user_id']
    
    # Get wallet
    wallet = execute_query("SELECT wallet_id FROM Wallet WHERE user_id = %s LIMIT 1;", (user_id,), fetch='one')
    if not wallet:
        flash('کیف پول شما یافت نشد.', 'danger')
        return redirect(url_for('reservations'))
        
    # Get passenger details from session
    passengers = session.get(f'passengers_{reservation_id}', [])
    if not passengers:
        flash('اطلاعات پرداخت منقضی شده است.', 'danger')
        return redirect(url_for('home'))
        
    # Parse arrays for Stored Procedure
    seat_ids = [p['seat_id'] for p in passengers]
    first_names = [p['first_name'] for p in passengers]
    last_names = [p['last_name'] for p in passengers]
    national_codes = [p['national_code'] for p in passengers]
    
    try:
        # Call Stored Procedure sp_pay_reservation
        execute_query(
            "SELECT sp_pay_reservation(%s, %s, %s, %s, %s, %s) AS paid;",
            (reservation_id, wallet['wallet_id'], first_names, last_names, national_codes, seat_ids)
        )
        
        # Clear passenger session info
        session.pop(f'passengers_{reservation_id}', None)
        
        flash('پرداخت با موفقیت انجام شد و بلیط‌های شما صادر گردید.', 'success')
        return redirect(url_for('tickets'))
    except Exception as e:
        flash(f"خطا در فرآیند پرداخت: {str(e).split('CONTEXT:')[0]}", 'danger')
        return redirect(url_for('checkout', reservation_id=reservation_id))

@app.route('/reservations')
@login_required
def reservations():
    user_id = session['user_id']
    
    res_list = execute_query("""
        SELECT r.*, t.departure_datetime, c.company_name,
               c_orig.city_name AS origin_city_name,
               c_dest.city_name AS destination_city_name
        FROM Reservation r
        JOIN Trip t ON r.trip_id = t.trip_id
        JOIN Company c ON t.company_id = c.company_id
        JOIN Route rt ON t.route_id = rt.route_id
        JOIN Station s_orig ON rt.origin_station_id = s_orig.station_id
        JOIN City c_orig ON s_orig.city_id = c_orig.city_id
        JOIN Station s_dest ON rt.destination_station_id = s_dest.station_id
        JOIN City c_dest ON s_dest.city_id = c_dest.city_id
        WHERE r.user_id = %s
        ORDER BY r.reservation_datetime DESC;
    """, (user_id,), fetch='all')
    
    for r in res_list:
        if isinstance(r['departure_datetime'], str):
            r['departure_datetime'] = datetime.strptime(r['departure_datetime'], '%Y-%m-%d %H:%M:%S')
        if isinstance(r['reservation_datetime'], str):
            r['reservation_datetime'] = datetime.strptime(r['reservation_datetime'], '%Y-%m-%d %H:%M:%S')
        if r['expires_at'] and isinstance(r['expires_at'], str):
            r['expires_at'] = datetime.strptime(r['expires_at'], '%Y-%m-%d %H:%M:%S')

    return render_template('reservations.html', reservations=res_list, active_page='reservations')

@app.route('/reservations/cancel', methods=['POST'])
@login_required
def cancel_reservation():
    res_id = int(request.form.get('reservation_id'))
    user_id = session['user_id']
    
    # Verify owner
    res = execute_query("SELECT 1 FROM Reservation WHERE reservation_id = %s AND user_id = %s LIMIT 1;", (res_id, user_id), fetch='one')
    if not res:
        flash('رزرو معتبر یافت نشد.', 'danger')
        return redirect(url_for('reservations'))
        
    try:
        # Call sp_cancel_reservation SP
        execute_query("SELECT sp_cancel_reservation(%s);", (res_id,))
        flash('رزرو با موفقیت لغو شد و بهای پرداختی (در صورت وجود) به کیف پول مسترد شد.', 'success')
    except Exception as e:
        flash(f"خطا در لغو رزرو: {str(e).split('CONTEXT:')[0]}", 'danger')
        
    return redirect(url_for('reservations'))

@app.route('/tickets')
@login_required
def tickets():
    user_id = session['user_id']
    
    tix = execute_query("""
        SELECT * FROM vw_user_tickets_detailed
        WHERE user_id = %s
        ORDER BY issued_at DESC;
    """, (user_id,), fetch='all')
    
    for t in tix:
        if isinstance(t['departure_datetime'], str):
            t['departure_datetime'] = datetime.strptime(t['departure_datetime'], '%Y-%m-%d %H:%M:%S')
        if isinstance(t['arrival_datetime'], str):
            t['arrival_datetime'] = datetime.strptime(t['arrival_datetime'], '%Y-%m-%d %H:%M:%S')
        if isinstance(t['issued_at'], str):
            t['issued_at'] = datetime.strptime(t['issued_at'], '%Y-%m-%d %H:%M:%S')

    return render_template('tickets.html', tickets=tix, active_page='tickets')

@app.route('/wallet')
@login_required
def wallet():
    user_id = session['user_id']
    
    wallet_data = execute_query("SELECT * FROM Wallet WHERE user_id = %s LIMIT 1;", (user_id,), fetch='one')
    txns = execute_query("""
        SELECT * FROM Financial_Transaction
        WHERE wallet_id = %s
        ORDER BY transaction_datetime DESC;
    """, (wallet_data['wallet_id'],), fetch='all')
    
    for tx in txns:
        if isinstance(tx['transaction_datetime'], str):
            tx['transaction_datetime'] = datetime.strptime(tx['transaction_datetime'], '%Y-%m-%d %H:%M:%S')

    return render_template('wallet.html', wallet=wallet_data, transactions=txns, active_page='wallet')

@app.route('/wallet/deposit', methods=['POST'])
@login_required
def wallet_deposit():
    user_id = session['user_id']
    amount = float(request.form.get('amount'))
    
    if amount <= 0:
        flash('مبلغ شارژ باید مثبت باشد.', 'danger')
        return redirect(url_for('wallet'))
        
    ref_code = f"DEP-WLT-{user_id}-{int(datetime.now().timestamp())}"
    
    try:
        # Call sp_deposit_to_wallet SP
        execute_query("SELECT sp_deposit_to_wallet(%s, %s, %s);", (user_id, amount, ref_code))
        flash(f"مبلغ {amount:,.0f} تومان با موفقیت به کیف پول واریز گردید.", 'success')
    except Exception as e:
        flash(f"خطا در افزایش اعتبار: {str(e).split('CONTEXT:')[0]}", 'danger')
        
    return redirect(url_for('wallet'))

@app.route('/payments')
@login_required
def payments():
    user_id = session['user_id']
    
    # Query payments history
    pays = execute_query("""
        SELECT p.*, r.trip_id, t.departure_datetime, c.company_name,
               c_orig.city_name AS origin_city_name,
               c_dest.city_name AS destination_city_name
        FROM Payment p
        JOIN Reservation r ON p.reservation_id = r.reservation_id
        JOIN Trip t ON r.trip_id = t.trip_id
        JOIN Company c ON t.company_id = c.company_id
        JOIN Route rt ON t.route_id = rt.route_id
        JOIN Station s_orig ON rt.origin_station_id = s_orig.station_id
        JOIN City c_orig ON s_orig.city_id = c_orig.city_id
        JOIN Station s_dest ON rt.destination_station_id = s_dest.station_id
        JOIN City c_dest ON s_dest.city_id = c_dest.city_id
        WHERE r.user_id = %s
        ORDER BY p.payment_datetime DESC;
    """, (user_id,), fetch='all')
    
    for p in pays:
        if isinstance(p['payment_datetime'], str):
            p['payment_datetime'] = datetime.strptime(p['payment_datetime'], '%Y-%m-%d %H:%M:%S')
        if isinstance(p['departure_datetime'], str):
            p['departure_datetime'] = datetime.strptime(p['departure_datetime'], '%Y-%m-%d %H:%M:%S')

    return render_template('payments.html', payments=pays, active_page='payments')

@app.route('/account')
@login_required
def account():
    user_id = session['user_id']
    
    user = execute_query("SELECT * FROM Users WHERE user_id = %s LIMIT 1;", (user_id,), fetch='one')
    wallet = execute_query("SELECT * FROM Wallet WHERE user_id = %s LIMIT 1;", (user_id,), fetch='one')
    
    # Fetch user statistics
    stats = {}
    stats['reservations_count'] = execute_query("SELECT COUNT(*) FROM Reservation WHERE user_id = %s;", (user_id,), fetch='one')['count']
    stats['tickets_count'] = execute_query("SELECT COUNT(*) FROM Ticket tk JOIN Reservation r ON tk.reservation_id = r.reservation_id WHERE r.user_id = %s AND tk.ticket_status = 'Active';", (user_id,), fetch='one')['count']
    
    return render_template('account.html', user=user, wallet=wallet, stats=stats, active_page='account')

@app.route('/account/update', methods=['POST'])
@login_required
def account_update():
    user_id = session['user_id']
    first_name = request.form.get('first_name')
    last_name = request.form.get('last_name')
    phone = request.form.get('phone')
    email = request.form.get('email')
    birth_date = request.form.get('birth_date')
    gender = request.form.get('gender')
    
    # Parse date
    if '/' in birth_date:
        parts = birth_date.split('/')
        fa_to_en = str.maketrans("۰۱۲۳۴۵۶۷۸۹", "0123456789")
        y = int(parts[0].translate(fa_to_en))
        m = int(parts[1].translate(fa_to_en))
        d = int(parts[2].translate(fa_to_en))
        if y < 1500:
            y = y + 621
        birth_date = f"{y:04d}-{m:02d}-{d:02d}"

    try:
        execute_query("""
            UPDATE Users 
            SET first_name = %s, last_name = %s, phone = %s, email = %s, birth_date = %s, gender = %s
            WHERE user_id = %s;
        """, (first_name, last_name, phone, email, birth_date, gender, user_id))
        
        session['first_name'] = first_name
        session['last_name'] = last_name
        session['email'] = email
        
        flash('اطلاعات کاربری با موفقیت بروزرسانی شد.', 'success')
    except Exception as e:
        flash(f"خطا در بروزرسانی اطلاعات: {str(e)}", 'danger')
        
    return redirect(url_for('account'))

@app.route('/account/change_password', methods=['POST'])
@login_required
def account_change_password():
    user_id = session['user_id']
    curr_pass = request.form.get('current_password')
    new_pass = request.form.get('new_password')
    conf_pass = request.form.get('confirm_password')
    
    if new_pass != conf_pass:
        flash('رمز عبور جدید و تکرار آن مطابقت ندارند.', 'danger')
        return redirect(url_for('account'))
        
    user = execute_query("SELECT password_hash FROM Users WHERE user_id = %s LIMIT 1;", (user_id,), fetch='one')
    
    if not check_password_hash(user['password_hash'], curr_pass):
        flash('رمز عبور فعلی اشتباه است.', 'danger')
        return redirect(url_for('account'))
        
    new_hash = generate_password_hash(new_pass, method='pbkdf2:sha256')
    
    execute_query("UPDATE Users SET password_hash = %s WHERE user_id = %s;", (new_hash, user_id))
    flash('رمز عبور شما با موفقیت تغییر یافت.', 'success')
    return redirect(url_for('account'))


# 3. Administrator Routes

@app.route('/admin')
@admin_required
def admin():
    # Calculate statistics
    stats = {}
    stats['users_count'] = execute_query("SELECT COUNT(*) FROM Users;", fetch='one')['count']
    stats['trips_count'] = execute_query("SELECT COUNT(*) FROM Trip WHERE status = 'Scheduled';", fetch='one')['count']
    stats['tickets_count'] = execute_query("SELECT COUNT(*) FROM Ticket WHERE ticket_status = 'Active';", fetch='one')['count']
    stats['total_revenue'] = execute_query("SELECT COALESCE(SUM(final_price), 0) AS total FROM Ticket WHERE ticket_status = 'Active';", fetch='one')['total']
    
    report_data = None
    if 'start_date' in request.args and 'end_date' in request.args:
        start_date = request.args.get('start_date')
        end_date = request.args.get('end_date')
        
        # Parse Dates
        fa_to_en = str.maketrans("۰۱۲۳۴۵۶۷۸۹", "0123456789")
        if '/' in start_date:
            parts = start_date.split('/')
            y = int(parts[0].translate(fa_to_en)) + (621 if int(parts[0].translate(fa_to_en)) < 1500 else 0)
            m = int(parts[1].translate(fa_to_en))
            d = int(parts[2].translate(fa_to_en))
            start_date = f"{y:04d}-{m:02d}-{d:02d} 00:00:00"
            
        if '/' in end_date:
            parts = end_date.split('/')
            y = int(parts[0].translate(fa_to_en)) + (621 if int(parts[0].translate(fa_to_en)) < 1500 else 0)
            m = int(parts[1].translate(fa_to_en))
            d = int(parts[2].translate(fa_to_en))
            end_date = f"{y:04d}-{m:02d}-{d:02d} 23:59:59"
            
        # Execute report querying temp table function
        try:
            report_data = execute_query(
                "SELECT * FROM fn_generate_sales_report(%s, %s);",
                (start_date, end_date),
                fetch='all'
            )
        except Exception as e:
            flash(f"خطا در ایجاد گزارش مالی: {str(e)}", 'danger')
            
    return render_template('admin.html', stats=stats, report_data=report_data, active_page='admin')

@app.route('/admin/create_user', methods=['POST'])
@admin_required
def admin_create_user():
    first_name = request.form.get('first_name')
    last_name = request.form.get('last_name')
    national_code = request.form.get('national_code')
    phone = request.form.get('phone')
    email = request.form.get('email')
    password = request.form.get('password')
    birth_date = request.form.get('birth_date')
    gender = request.form.get('gender')
    status = request.form.get('status')
    role = request.form.get('role')
    
    # Parse Date
    if '/' in birth_date:
        parts = birth_date.split('/')
        fa_to_en = str.maketrans("۰۱۲۳۴۵۶۷۸۹", "0123456789")
        y = int(parts[0].translate(fa_to_en)) + (621 if int(parts[0].translate(fa_to_en)) < 1500 else 0)
        m = int(parts[1].translate(fa_to_en))
        d = int(parts[2].translate(fa_to_en))
        birth_date = f"{y:04d}-{m:02d}-{d:02d}"

    existing = execute_query(
        "SELECT 1 FROM Users WHERE email = %s OR phone = %s OR national_code = %s LIMIT 1;",
        (email, phone, national_code),
        fetch='one'
    )
    if existing:
        flash('کاربری با این مشخصات ایمیل/موبایل/کد ملی قبلاً ثبت شده است.', 'danger')
        return redirect(url_for('admin'))

    password_hash = generate_password_hash(password, method='pbkdf2:sha256')

    try:
        execute_query("""
            INSERT INTO Users (first_name, last_name, national_code, phone, email, password_hash, birth_date, gender, status, role)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s);
        """, (first_name, last_name, national_code, phone, email, password_hash, birth_date, gender, status, role))
        
        flash(f"کاربر جدید ({first_name} {last_name}) با سطح دسترسی {role} ایجاد شد.", 'success')
    except Exception as e:
        flash(f"خطا در ایجاد کاربر: {str(e)}", 'danger')

    return redirect(url_for('admin'))

@app.route('/admin/backup')
@admin_required
def admin_backup():
    backup_file_path = "/tmp/tripbook_backup.sql"
    try:
        backup_db(backup_file_path)
        return send_file(
            backup_file_path,
            as_attachment=True,
            download_name="tripbook_backup.sql",
            mimetype="text/plain"
        )
    except Exception as e:
        flash(f"خطا در پشتیبان‌گیری: {str(e)}", 'danger')
        return redirect(url_for('admin'))

@app.route('/admin/restore', methods=['POST'])
@admin_required
def admin_restore():
    if 'backup_file' not in request.files:
        flash('فایلی ارسال نشده است.', 'danger')
        return redirect(url_for('admin'))
        
    file = request.files['backup_file']
    if file.filename == '':
        flash('فایلی انتخاب نشده است.', 'danger')
        return redirect(url_for('admin'))

    restore_file_path = "/tmp/tripbook_restore_uploaded.sql"
    file.save(restore_file_path)

    try:
        restore_db(restore_file_path)
        flash('پایگاه داده با موفقیت بازیابی شد.', 'success')
    except Exception as e:
        flash(f"خطا در بازیابی پایگاه داده: {str(e)}", 'danger')

    return redirect(url_for('admin'))


# 4. Dynamic Database CRUD table views for Admin

@app.route('/admin/table/<table_name>')
@admin_required
def admin_table(table_name):
    if table_name not in WHITELISTED_TABLES:
        flash('جدول نامعتبر است.', 'danger')
        return redirect(url_for('admin'))
        
    # Get table columns metadata
    columns = execute_query("""
        SELECT column_name, data_type, is_nullable
        FROM information_schema.columns
        WHERE table_name = %s
        ORDER BY ordinal_position;
    """, (table_name.lower(),), fetch='all')
    
    pk_name = PK_MAP[table_name]
    
    # Query row to edit if edit_id is provided
    edit_row = None
    edit_id = request.args.get('edit_id')
    if edit_id:
        if isinstance(pk_name, str):
            edit_row = execute_query(
                f"SELECT * FROM {table_name} WHERE {pk_name} = %s LIMIT 1;",
                (edit_id,),
                fetch='one'
            )
        else:
            # Composite keys: format is val1,val2
            parts = edit_id.split(',')
            if len(parts) == 2:
                edit_row = execute_query(
                    f"SELECT * FROM {table_name} WHERE {pk_name[0]} = %s AND {pk_name[1]} = %s LIMIT 1;",
                    (parts[0], parts[1]),
                    fetch='one'
                )

    # Advanced multi-field filtering
    search_col1 = request.args.get('search_col1', '').strip()
    search_val1 = request.args.get('search_val1', '').strip()
    search_col2 = request.args.get('search_col2', '').strip()
    search_val2 = request.args.get('search_val2', '').strip()

    query = f"SELECT * FROM {table_name}"
    params = []
    
    conditions = []
    # Make sure we only allow column names that actually exist in the table columns metadata list to prevent injection
    valid_cols = [c['column_name'] for c in columns]
    
    if search_col1 in valid_cols and search_val1:
        conditions.append(f"{search_col1}::text ILIKE %s")
        params.append(f"%{search_val1}%")
        
    if search_col2 in valid_cols and search_val2:
        conditions.append(f"{search_col2}::text ILIKE %s")
        params.append(f"%{search_val2}%")
        
    if conditions:
        query += " WHERE " + " AND ".join(conditions)
        
    query += " LIMIT 100;"
    
    rows = execute_query(query, tuple(params), fetch='all')

    return render_template(
        'admin_table.html',
        table_name=table_name,
        columns=columns,
        rows=rows,
        pk_name=pk_name,
        edit_row=edit_row,
        active_page='admin'
    )

@app.route('/admin/table/<table_name>/insert', methods=['POST'])
@admin_required
def admin_table_insert(table_name):
    if table_name not in WHITELISTED_TABLES:
        return 'Invalid Table Name', 400
        
    columns = execute_query("SELECT column_name FROM information_schema.columns WHERE table_name = %s;", (table_name.lower(),), fetch='all')
    valid_cols = [c['column_name'] for c in columns]
    pk_name = PK_MAP[table_name]
    
    cols = []
    vals = []
    params = []
    
    for col in valid_cols:
        # Don't manually insert primary keys unless composite or specific ones
        if col == pk_name and table_name not in ['Trip_Seat']:
            continue
            
        form_val = request.form.get(f"val_{col}")
        if form_val is not None:
            cols.append(col)
            if form_val.strip() == '' or form_val.lower() == 'null':
                vals.append("NULL")
            else:
                vals.append("%s")
                # Handle boolean casts
                if form_val.lower() == 'true':
                    params.append(True)
                elif form_val.lower() == 'false':
                    params.append(False)
                else:
                    params.append(form_val)
                    
    if not cols:
        flash('هیچ داده‌ای برای درج ارسال نشده است.', 'danger')
        return redirect(url_for('admin_table', table_name=table_name))
        
    query = f"INSERT INTO {table_name} ({', '.join(cols)}) VALUES ({', '.join(vals)});"
    
    try:
        execute_query(query, tuple(params))
        flash('رکورد جدید با موفقیت درج شد.', 'success')
    except Exception as e:
        flash(f"خطا در درج رکورد: {str(e)}", 'danger')
        
    return redirect(url_for('admin_table', table_name=table_name))

@app.route('/admin/table/<table_name>/update', methods=['POST'])
@admin_required
def admin_table_update(table_name):
    if table_name not in WHITELISTED_TABLES:
        return 'Invalid Table Name', 400
        
    columns = execute_query("SELECT column_name FROM information_schema.columns WHERE table_name = %s;", (table_name.lower(),), fetch='all')
    valid_cols = [c['column_name'] for c in columns]
    pk_name = PK_MAP[table_name]
    
    sets = []
    params = []
    
    for col in valid_cols:
        # Skip primary key columns in updates
        if col == pk_name or col in pk_name:
            continue
            
        form_val = request.form.get(f"val_{col}")
        if form_val is not None:
            if form_val.strip() == '' or form_val.lower() == 'null':
                sets.append(f"{col} = NULL")
            else:
                sets.append(f"{col} = %s")
                if form_val.lower() == 'true':
                    params.append(True)
                elif form_val.lower() == 'false':
                    params.append(False)
                else:
                    params.append(form_val)
                    
    if not sets:
        flash('هیچ تغییری اعمال نشد.', 'info')
        return redirect(url_for('admin_table', table_name=table_name))

    # Append primary key values for WHERE clause
    if isinstance(pk_name, str):
        pk_val = request.form.get('pk_val')
        query = f"UPDATE {table_name} SET {', '.join(sets)} WHERE {pk_name} = %s;"
        params.append(pk_val)
    else:
        # Composite PK
        pk_val1 = request.form.get('pk_val1')
        pk_val2 = request.form.get('pk_val2')
        query = f"UPDATE {table_name} SET {', '.join(sets)} WHERE {pk_name[0]} = %s AND {pk_name[1]} = %s;"
        params.extend([pk_val1, pk_val2])
        
    try:
        execute_query(query, tuple(params))
        flash('رکورد با موفقیت ویرایش شد.', 'success')
    except Exception as e:
        flash(f"خطا در ویرایش رکورد: {str(e)}", 'danger')
        
    return redirect(url_for('admin_table', table_name=table_name))

@app.route('/admin/table/<table_name>/delete', methods=['POST'])
@admin_required
def admin_table_delete(table_name):
    if table_name not in WHITELISTED_TABLES:
        return 'Invalid Table Name', 400
        
    pk_name = PK_MAP[table_name]
    
    if isinstance(pk_name, str):
        pk_val = request.form.get('pk_val')
        query = f"DELETE FROM {table_name} WHERE {pk_name} = %s;"
        params = (pk_val,)
    else:
        # Composite keys
        pk_val1 = request.form.get('pk_val1')
        pk_val2 = request.form.get('pk_val2')
        query = f"DELETE FROM {table_name} WHERE {pk_name[0]} = %s AND {pk_name[1]} = %s;"
        params = (pk_val1, pk_val2)
        
    try:
        execute_query(query, params)
        flash('رکورد با موفقیت حذف شد.', 'success')
    except Exception as e:
        flash(f"خطا در حذف رکورد: {str(e)}", 'danger')
        
    return redirect(url_for('admin_table', table_name=table_name))



if __name__ == '__main__':
    # Initialize and seed before running locally
    try:
        init_db()
        seed_db()
    except Exception as e:
        print(f"Pre-run DB Error: {e}")
        
    app.run(host='0.0.0.0', port=5001, debug=True)
