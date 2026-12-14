
from datetime import date
import secrets

from flask import Flask, render_template, request, session, redirect, url_for
from werkzeug.security import generate_password_hash, check_password_hash

from database import get_db_connection


print("WORLD HOTELS UPDATED APP IS RUNNING!")

app = Flask(__name__)
app.secret_key = 'world_hotels_secret_key_change_this'


# =====================================
# 1. HOMEPAGE
# =====================================

@app.route('/')
def home():
    return render_template('index.html')


# =====================================
# 2. HOTELS PAGE WITH SEARCH
# =====================================

@app.route('/hotels')
def hotels():

    city = request.args.get('city', '').strip()

    connection = get_db_connection()

    if connection is None:
        return "Database connection failed!"

    cursor = connection.cursor(dictionary=True)

    try:
        cursor.execute("""
            SELECT
                h.hotel_id,
                h.hotel_name,
                h.address,
                h.description,
                c.city_name,
                hp.peak_price,
                hp.off_peak_price
            FROM hotels h
            JOIN cities c ON h.city_id = c.city_id
            LEFT JOIN hotel_pricing hp ON c.city_id = hp.city_id
            WHERE c.city_name LIKE %s
            ORDER BY c.city_name
        """, ('%' + city + '%',))

        hotel_list = cursor.fetchall()

        return render_template(
            'hotels.html',
            hotels=hotel_list,
            search_city=city
        )

    finally:
        cursor.close()
        connection.close()


# =====================================
# 3. HOTEL DETAILS PAGE
# =====================================

@app.route('/hotel/<int:hotel_id>')
def hotel_details(hotel_id):

    connection = get_db_connection()

    if connection is None:
        return "Database connection failed!"

    cursor = connection.cursor(dictionary=True)

    try:
        cursor.execute("""
            SELECT
                h.hotel_id,
                h.hotel_name,
                h.address,
                h.description,
                c.city_name,
                hp.peak_price,
                hp.off_peak_price
            FROM hotels h
            JOIN cities c ON h.city_id = c.city_id
            LEFT JOIN hotel_pricing hp ON c.city_id = hp.city_id
            WHERE h.hotel_id = %s
        """, (hotel_id,))

        hotel = cursor.fetchone()

        if hotel is None:
            return "Hotel not found!", 404

        cursor.execute("""
            SELECT
                rt.room_type_id,
                rt.type_name,
                rt.price_multiplier,
                rt.max_guests,
                COUNT(r.room_id) AS total_rooms
            FROM room_types rt
            LEFT JOIN rooms r
                ON rt.room_type_id = r.room_type_id
                AND r.hotel_id = %s
            GROUP BY
                rt.room_type_id,
                rt.type_name,
                rt.price_multiplier,
                rt.max_guests
        """, (hotel_id,))

        room_types = cursor.fetchall()

        cursor.execute("""
            SELECT DISTINCT f.feature_name
            FROM rooms r
            JOIN room_features rf ON r.room_id = rf.room_id
            JOIN features f ON rf.feature_id = f.feature_id
            WHERE r.hotel_id = %s
            ORDER BY f.feature_name
        """, (hotel_id,))

        features = cursor.fetchall()

        return render_template(
            'hotel_details.html',
            hotel=hotel,
            room_types=room_types,
            features=features
        )

    finally:
        cursor.close()
        connection.close()


# =====================================
# 4. USER REGISTRATION
# =====================================

@app.route('/register', methods=['GET', 'POST'])
def register():

    if request.method == 'POST':

        full_name = request.form.get('full_name', '').strip()
        email = request.form.get('email', '').strip()
        password = request.form.get('password', '')
        confirm_password = request.form.get('confirm_password', '')

        if not full_name or not email or not password:
            return render_template(
                'register.html',
                error="Please fill in all fields."
            )

        if len(password) < 8:
            return render_template(
                'register.html',
                error="Password must be at least 8 characters."
            )

        if password != confirm_password:
            return render_template(
                'register.html',
                error="Passwords do not match."
            )

        connection = get_db_connection()

        if connection is None:
            return "Database connection failed!"

        cursor = connection.cursor(dictionary=True)

        try:
            cursor.execute(
                "SELECT user_id FROM users WHERE email = %s",
                (email,)
            )

            existing_user = cursor.fetchone()

            if existing_user:
                return render_template(
                    'register.html',
                    error="This email is already registered."
                )

            password_hash = generate_password_hash(password)

            cursor.execute("""
                INSERT INTO users
                (full_name, email, password_hash, role)
                VALUES (%s, %s, %s, 'standard')
            """, (full_name, email, password_hash))

            connection.commit()

            return render_template(
                'register.html',
                success="Your account has been created successfully!"
            )

        except Exception as error:
            connection.rollback()
            return f"Registration failed: {error}"

        finally:
            cursor.close()
            connection.close()

    return render_template('register.html')


# =====================================
# 5. USER LOGIN
# =====================================

@app.route('/login', methods=['GET', 'POST'])
def login():

    if request.method == 'POST':

        email = request.form.get('email', '').strip()
        password = request.form.get('password', '')

        connection = get_db_connection()

        if connection is None:
            return "Database connection failed!"

        cursor = connection.cursor(dictionary=True)

        try:
            cursor.execute("""
                SELECT user_id, full_name, email, password_hash, role
                FROM users
                WHERE email = %s
            """, (email,))

            user = cursor.fetchone()

            if user and check_password_hash(
                user['password_hash'], password
            ):

                session['user_id'] = user['user_id']
                session['full_name'] = user['full_name']
                session['role'] = user['role']

                return redirect(url_for('home'))

            return render_template(
                'login.html',
                error="Invalid email or password."
            )

        finally:
            cursor.close()
            connection.close()

    return render_template('login.html')


# =====================================
# 6. USER LOGOUT
# =====================================

@app.route('/logout')
def logout():

    session.clear()

    return redirect(url_for('home'))


# =====================================
# 7. MY BOOKINGS
# =====================================

# =====================================
# ADMIN DASHBOARD
# =====================================

@app.route('/admin')
def admin_dashboard():

    # Only admins can access this page
    if 'user_id' not in session:
        return redirect(url_for('login'))

    if session.get('role') != 'admin':
        return "Access denied! Admins only.", 403

    connection = get_db_connection()

    if connection is None:
        return "Database connection failed!"

    cursor = connection.cursor(dictionary=True)

    try:
        cursor.execute("""
            SELECT
                b.booking_id,
                b.booking_reference,
                b.check_in,
                b.check_out,
                b.total_guests,
                b.number_of_rooms,
                b.total_price,
                b.booking_status,
                u.full_name,
                u.email,
                (
                    SELECT GROUP_CONCAT(
                        DISTINCT CONCAT(h.hotel_name, ' - ', c.city_name)
                        SEPARATOR ', '
                    )
                    FROM booking_rooms br
                    JOIN rooms r ON br.room_id = r.room_id
                    JOIN hotels h ON r.hotel_id = h.hotel_id
                    JOIN cities c ON h.city_id = c.city_id
                    WHERE br.booking_id = b.booking_id
                ) AS hotel_details

            FROM bookings b
            JOIN users u ON b.user_id = u.user_id
            ORDER BY b.booking_date DESC
        """)

        bookings = cursor.fetchall()

        total_bookings = len(bookings)

        confirmed = sum(
            1 for b in bookings
            if b['booking_status'] == 'confirmed'
        )

        cancelled = sum(
            1 for b in bookings
            if b['booking_status'] == 'cancelled'
        )

        completed = sum(
            1 for b in bookings
            if b['booking_status'] == 'completed'
        )

        return render_template(
            'admin_dashboard.html',
            bookings=bookings,
            total_bookings=total_bookings,
            confirmed=confirmed,
            cancelled=cancelled,
            completed=completed
        )

    finally:
        cursor.close()
        connection.close()


# =====================================
# ADMIN VIEW BOOKING DETAILS
# =====================================

# =====================================
# ADMIN MANAGE HOTELS - VIEW ALL
# =====================================

@app.route('/admin/manage-hotels')
def admin_manage_hotels():

    if 'user_id' not in session:
        return redirect(url_for('login'))

    if session.get('role') != 'admin':
        return "Access denied! Admins only.", 403

    connection = get_db_connection()

    if connection is None:
        return "Database connection failed!"

    cursor = connection.cursor(dictionary=True)

    try:
        cursor.execute("""
            SELECT
                h.hotel_id,
                h.hotel_name,
                h.address,
                h.description,
                c.city_name,
                COUNT(r.room_id) AS total_rooms
            FROM hotels h
            JOIN cities c ON h.city_id = c.city_id
            LEFT JOIN rooms r ON h.hotel_id = r.hotel_id
            GROUP BY
                h.hotel_id,
                h.hotel_name,
                h.address,
                h.description,
                c.city_name
            ORDER BY c.city_name, h.hotel_name
        """)

        hotel_list = cursor.fetchall()

        return render_template(
            'admin_manage_hotels.html',
            hotels=hotel_list
        )

    finally:
        cursor.close()
        connection.close()


# =====================================
# ADMIN EDIT HOTEL
# =====================================

@app.route('/admin/edit-hotel/<int:hotel_id>', methods=['GET', 'POST'])
def admin_edit_hotel(hotel_id):

    if 'user_id' not in session:
        return redirect(url_for('login'))

    if session.get('role') != 'admin':
        return "Access denied! Admins only.", 403

    connection = get_db_connection()

    if connection is None:
        return "Database connection failed!"

    cursor = connection.cursor(dictionary=True)

    try:
        cursor.execute("""
            SELECT *
            FROM hotels
            WHERE hotel_id = %s
        """, (hotel_id,))

        hotel = cursor.fetchone()

        if hotel is None:
            return "Hotel not found!", 404

        cursor.execute("""
            SELECT city_id, city_name
            FROM cities
            ORDER BY city_name
        """)

        cities = cursor.fetchall()

        if request.method == 'POST':

            hotel_name = request.form.get('hotel_name', '').strip()
            city_id = request.form.get('city_id', '').strip()
            address = request.form.get('address', '').strip()
            description = request.form.get('description', '').strip()

            if not hotel_name or not city_id or not address:
                return render_template(
                    'admin_edit_hotel.html',
                    hotel=hotel,
                    cities=cities,
                    error="Please fill in all required fields."
                )

            cursor.execute("""
                SELECT city_id
                FROM cities
                WHERE city_id = %s
            """, (city_id,))

            if cursor.fetchone() is None:
                return render_template(
                    'admin_edit_hotel.html',
                    hotel=hotel,
                    cities=cities,
                    error="Please select a valid city."
                )

            cursor.execute("""
                UPDATE hotels
                SET
                    hotel_name = %s,
                    city_id = %s,
                    address = %s,
                    description = %s
                WHERE hotel_id = %s
            """, (
                hotel_name,
                city_id,
                address,
                description,
                hotel_id
            ))

            connection.commit()

            return redirect(url_for('admin_manage_hotels'))

        return render_template(
            'admin_edit_hotel.html',
            hotel=hotel,
            cities=cities
        )

    except Exception as error:
        connection.rollback()
        return f"Could not update hotel: {error}"

    finally:
        cursor.close()
        connection.close()


# =====================================
# ADMIN DELETE HOTEL
# =====================================

@app.route('/admin/delete-hotel/<int:hotel_id>', methods=['POST'])
def admin_delete_hotel(hotel_id):

    if 'user_id' not in session:
        return redirect(url_for('login'))

    if session.get('role') != 'admin':
        return "Access denied! Admins only.", 403

    connection = get_db_connection()

    if connection is None:
        return "Database connection failed!"

    cursor = connection.cursor(dictionary=True)

    try:
        cursor.execute("""
            SELECT hotel_id
            FROM hotels
            WHERE hotel_id = %s
        """, (hotel_id,))

        hotel = cursor.fetchone()

        if hotel is None:
            return "Hotel not found!", 404

        # Do not delete hotels that have rooms.
        # This protects room and booking records.

        cursor.execute("""
            SELECT COUNT(*) AS total_rooms
            FROM rooms
            WHERE hotel_id = %s
        """, (hotel_id,))

        room_count = cursor.fetchone()['total_rooms']

        if room_count > 0:
            return """
                <h2>Hotel Cannot Be Deleted</h2>
                <p>This hotel has rooms attached to it.</p>
                <p>Its records are protected.</p>
                <a href="/admin/manage-hotels">Back to Manage Hotels</a>
            """

        cursor.execute("""
            DELETE FROM hotels
            WHERE hotel_id = %s
        """, (hotel_id,))

        connection.commit()

        return redirect(url_for('admin_manage_hotels'))

    except Exception as error:
        connection.rollback()
        return f"Could not delete hotel: {error}"

    finally:
        cursor.close()
        connection.close()

# =====================================
# ADMIN ADD HOTEL
# =====================================

@app.route('/admin/add-hotel', methods=['GET', 'POST'])
def admin_add_hotel():

    if 'user_id' not in session:
        return redirect(url_for('login'))

    if session.get('role') != 'admin':
        return "Access denied! Admins only.", 403

    connection = get_db_connection()

    if connection is None:
        return "Database connection failed!"

    cursor = connection.cursor(dictionary=True)

    try:
        cursor.execute("""
            SELECT city_id, city_name
            FROM cities
            ORDER BY city_name
        """)

        cities = cursor.fetchall()

        if request.method == 'POST':

            hotel_name = request.form.get('hotel_name', '').strip()
            city_id = request.form.get('city_id', '').strip()
            address = request.form.get('address', '').strip()
            description = request.form.get('description', '').strip()

            if not hotel_name or not city_id or not address:
                return render_template(
                    'admin_add_hotel.html',
                    cities=cities,
                    error="Please fill in all required fields."
                )

            cursor.execute("""
                SELECT city_id
                FROM cities
                WHERE city_id = %s
            """, (city_id,))

            if cursor.fetchone() is None:
                return render_template(
                    'admin_add_hotel.html',
                    cities=cities,
                    error="Please select a valid city."
                )

            cursor.execute("""
                INSERT INTO hotels (
                    city_id,
                    hotel_name,
                    address,
                    description
                )
                VALUES (%s, %s, %s, %s)
            """, (
                city_id,
                hotel_name,
                address,
                description
            ))

            connection.commit()

            return redirect(url_for('hotels'))

        return render_template(
            'admin_add_hotel.html',
            cities=cities
        )

    except Exception as error:
        connection.rollback()
        return f"Could not add hotel: {error}"

    finally:
        cursor.close()
        connection.close()

@app.route('/admin/booking/<int:booking_id>')
def admin_booking_details(booking_id):

    # Only admins can access this page
    if 'user_id' not in session:
        return redirect(url_for('login'))

    if session.get('role') != 'admin':
        return "Access denied! Admins only.", 403

    connection = get_db_connection()

    if connection is None:
        return "Database connection failed!"

    cursor = connection.cursor(dictionary=True)

    try:
        # Get main booking and customer information
        cursor.execute("""
            SELECT
                b.*,
                u.full_name,
                u.email
            FROM bookings b
            JOIN users u ON b.user_id = u.user_id
            WHERE b.booking_id = %s
        """, (booking_id,))

        booking = cursor.fetchone()

        if booking is None:
            return "Booking not found!", 404

        # Get hotel and room information
        cursor.execute("""
            SELECT
                h.hotel_name,
                h.address,
                c.city_name,
                rt.type_name,
                br.guests,
                br.nightly_rate,
                r.room_number
            FROM booking_rooms br
            JOIN rooms r ON br.room_id = r.room_id
            JOIN hotels h ON r.hotel_id = h.hotel_id
            JOIN cities c ON h.city_id = c.city_id
            JOIN room_types rt ON r.room_type_id = rt.room_type_id
            WHERE br.booking_id = %s
        """, (booking_id,))

        booking_rooms = cursor.fetchall()

        # Get payment information
        cursor.execute("""
            SELECT *
            FROM payments
            WHERE booking_id = %s
            ORDER BY payment_date DESC
        """, (booking_id,))

        payments = cursor.fetchall()

        # Get cancellation information, if available
        cursor.execute("""
            SELECT *
            FROM cancellations
            WHERE booking_id = %s
        """, (booking_id,))

        cancellation = cursor.fetchone()

        return render_template(
            'admin_booking_details.html',
            booking=booking,
            booking_rooms=booking_rooms,
            payments=payments,
            cancellation=cancellation
        )

    finally:
        cursor.close()
        connection.close()

@app.route('/my-bookings')
def my_bookings():

    if 'user_id' not in session:
        return redirect(url_for('login'))

    connection = get_db_connection()

    if connection is None:
        return "Database connection failed!"

    cursor = connection.cursor(dictionary=True)

    try:
        cursor.execute("""
            SELECT
                booking_id,
                booking_reference,
                check_in,
                check_out,
                total_guests,
                number_of_rooms,
                total_price,
                currency_code,
                booking_status
            FROM bookings
            WHERE user_id = %s
            ORDER BY booking_date DESC
        """, (session['user_id'],))

        booking_list = cursor.fetchall()

        return render_template(
            'my_bookings.html',
            bookings=booking_list
        )

    finally:
        cursor.close()
        connection.close()


# =====================================
# 8. BOOKING RECEIPT
# =====================================

@app.route('/receipt/<int:booking_id>')
def receipt(booking_id):

    if 'user_id' not in session:
        return redirect(url_for('login'))

    connection = get_db_connection()

    if connection is None:
        return "Database connection failed!"

    cursor = connection.cursor(dictionary=True)

    try:
        cursor.execute("""
            SELECT *
            FROM bookings
            WHERE booking_id = %s
            AND user_id = %s
        """, (booking_id, session['user_id']))

        booking = cursor.fetchone()

        if booking is None:
            return "Booking not found!", 404

        nights = (
            booking['check_out'] - booking['check_in']
        ).days

        return render_template(
            'receipt.html',
            booking=booking,
            nights=nights
        )

    finally:
        cursor.close()
        connection.close()


# =====================================
# 9. CANCEL BOOKING
# =====================================

@app.route('/cancel-booking/<int:booking_id>', methods=['POST'])
def cancel_booking(booking_id):

    if 'user_id' not in session:
        return redirect(url_for('login'))

    connection = get_db_connection()

    if connection is None:
        return "Database connection failed!"

    cursor = connection.cursor(dictionary=True)

    try:
        # Find the customer's booking

        cursor.execute("""
            SELECT *
            FROM bookings
            WHERE booking_id = %s
            AND user_id = %s
            FOR UPDATE
        """, (booking_id, session['user_id']))

        booking = cursor.fetchone()

        if booking is None:
            connection.rollback()
            return "Booking not found.", 404

        # Check booking status

        if booking['booking_status'] != 'confirmed':
            connection.rollback()
            return "This booking cannot be cancelled."

        # Calculate days before check-in

        today = date.today()

        days_before_checkin = (
            booking['check_in'] - today
        ).days

        if days_before_checkin < 0:
            connection.rollback()
            return "You cannot cancel a booking after check-in."

        # Calculate cancellation percentage

        if days_before_checkin > 60:
            charge_percentage = 0
        elif days_before_checkin >= 30:
            charge_percentage = 50
        else:
            charge_percentage = 100

        # Calculate cancellation charge and refund

        total_price = float(booking['total_price'])

        cancellation_charge = (
            total_price * charge_percentage / 100
        )

        refund_amount = total_price - cancellation_charge

        # Save cancellation information

        cursor.execute("""
            INSERT INTO cancellations (
                booking_id,
                cancellation_date,
                cancellation_charge,
                refund_amount,
                cancellation_reason
            )
            VALUES (
                %s,
                CURRENT_TIMESTAMP,
                %s,
                %s,
                %s
            )
        """, (
            booking_id,
            cancellation_charge,
            refund_amount,
            'Cancelled by customer'
        ))

        # Update booking status

        cursor.execute("""
            UPDATE bookings
            SET booking_status = 'cancelled'
            WHERE booking_id = %s
        """, (booking_id,))

        # Update simulated payment status

        if refund_amount > 0:
            cursor.execute("""
                UPDATE payments
                SET payment_status = 'refunded'
                WHERE booking_id = %s
                AND payment_status = 'successful'
            """, (booking_id,))

        # Save database changes

        connection.commit()

        return f"""
            <h1>Booking Cancelled Successfully!</h1>

            <p>Booking Reference:
            {booking['booking_reference']}</p>

            <p>Cancellation Charge:
            £{cancellation_charge:.2f}</p>

            <p>Refund Amount:
            £{refund_amount:.2f}</p>

            <p>This is a simulated refund.</p>

            <a href="/my-bookings">
                Back to My Bookings
            </a>
        """

    except Exception as error:

        connection.rollback()

        return f"Cancellation failed: {error}"

    finally:
        cursor.close()
        connection.close()


# =====================================
# 10. BOOKING PAGE AND PRICE CALCULATION
# =====================================

@app.route('/booking', methods=['GET', 'POST'])
def booking():

    if 'user_id' not in session:
        return redirect(url_for('login'))

    connection = get_db_connection()

    if connection is None:
        return "Database connection failed!"

    cursor = connection.cursor(dictionary=True)

    try:
        cursor.execute("""
            SELECT city_id, city_name
            FROM cities
            ORDER BY city_name
        """)

        cities = cursor.fetchall()

        cursor.execute("""
            SELECT hotel_id, hotel_name, city_id
            FROM hotels
            ORDER BY hotel_name
        """)

        hotels = cursor.fetchall()

        cursor.execute("""
            SELECT
                room_type_id,
                type_name,
                price_multiplier,
                max_guests
            FROM room_types
            ORDER BY room_type_id
        """)

        room_types = cursor.fetchall()

        if request.method == 'POST':

            try:
                city_id = int(request.form.get('city_id', ''))
                hotel_id = int(request.form.get('hotel_id', ''))
                room_type_id = int(request.form.get('room_type_id', ''))
                number_of_rooms = int(request.form.get('number_of_rooms', ''))
                guests = int(request.form.get('guests', ''))

                check_in = date.fromisoformat(
                    request.form.get('check_in', '')
                )

                check_out = date.fromisoformat(
                    request.form.get('check_out', '')
                )

            except (ValueError, TypeError):
                return "Please enter valid booking details."

            today = date.today()

            nights = (check_out - check_in).days

            if check_in < today:
                return "Check-in date cannot be in the past."

            if nights <= 0:
                return "Check-out must be after check-in."

            if nights > 30:
                return "Maximum stay is 30 nights."

            days_in_advance = (check_in - today).days

            if days_in_advance > 90:
                return "Bookings are only allowed up to 90 days in advance."

            if number_of_rooms < 1 or number_of_rooms > 10:
                return "Please select between 1 and 10 rooms."

            if guests < number_of_rooms:
                return "Each selected room must have at least one guest."

            cursor.execute("""
                SELECT
                    h.hotel_id,
                    h.hotel_name,
                    c.city_id,
                    c.city_name,
                    hp.peak_price,
                    hp.off_peak_price
                FROM hotels h
                JOIN cities c ON h.city_id = c.city_id
                JOIN hotel_pricing hp ON c.city_id = hp.city_id
                WHERE h.hotel_id = %s
                AND c.city_id = %s
            """, (hotel_id, city_id))

            hotel = cursor.fetchone()

            if hotel is None:
                return "Please select a valid hotel and city."

            cursor.execute("""
                SELECT
                    room_type_id,
                    type_name,
                    price_multiplier,
                    max_guests
                FROM room_types
                WHERE room_type_id = %s
            """, (room_type_id,))

            selected_room = cursor.fetchone()

            if selected_room is None:
                return "Please select a valid room type."

            maximum_guests = (
                selected_room['max_guests'] * number_of_rooms
            )

            if guests > maximum_guests:
                return (
                    f"These rooms can accommodate a maximum "
                    f"of {maximum_guests} guests."
                )

            peak_months = [4, 5, 6, 7, 8, 11, 12]

            if check_in.month in peak_months:
                standard_rate = float(hotel['peak_price'])
            else:
                standard_rate = float(hotel['off_peak_price'])

            multiplier = float(selected_room['price_multiplier'])

            room_price_per_night = (
                standard_rate * multiplier * number_of_rooms
            )

            extra_guest_charge = 0

            if selected_room['type_name'] == 'Double':

                extra_guests = min(
                    max(guests - number_of_rooms, 0),
                    number_of_rooms
                )

                extra_guest_charge = (
                    extra_guests * standard_rate * 0.10
                )

            subtotal = (
                room_price_per_night + extra_guest_charge
            ) * nights

            discount_percentage = 0

            if 80 <= days_in_advance <= 90:
                discount_percentage = 30
            elif 60 <= days_in_advance <= 79:
                discount_percentage = 20
            elif 45 <= days_in_advance <= 59:
                discount_percentage = 10

            discount = (
                subtotal * discount_percentage / 100
            )

            total_price = subtotal - discount

            return render_template(
                'booking_confirmation.html',
                hotel=hotel,
                check_in=check_in,
                check_out=check_out,
                room_type=selected_room['type_name'],
                room_type_id=selected_room['room_type_id'],
                number_of_rooms=number_of_rooms,
                guests=guests,
                nights=nights,
                subtotal=subtotal,
                discount=discount,
                total_price=total_price,
                discount_percentage=discount_percentage
            )

        return render_template(
            'booking.html',
            cities=cities,
            hotels=hotels,
            room_types=room_types
        )

    finally:
        cursor.close()
        connection.close()


# =====================================
# 11. CONFIRM AND SAVE BOOKING
# =====================================

@app.route('/confirm-booking', methods=['POST'])
def confirm_booking():

    if 'user_id' not in session:
        return redirect(url_for('login'))

    connection = get_db_connection()

    if connection is None:
        return "Database connection failed!"

    cursor = connection.cursor(dictionary=True)

    try:
        hotel_id = int(request.form.get('hotel_id', ''))
        room_type_id = int(request.form.get('room_type_id', ''))
        number_of_rooms = int(request.form.get('number_of_rooms', ''))
        guests = int(request.form.get('guests', ''))

        check_in = date.fromisoformat(
            request.form.get('check_in', '')
        )

        check_out = date.fromisoformat(
            request.form.get('check_out', '')
        )

        today = date.today()

        nights = (check_out - check_in).days
        days_in_advance = (check_in - today).days

        if nights < 1 or nights > 30:
            raise ValueError("Stay must be between 1 and 30 nights.")

        if days_in_advance < 0 or days_in_advance > 90:
            raise ValueError(
                "Bookings must be made up to 90 days in advance."
            )

        if number_of_rooms < 1 or number_of_rooms > 10:
            raise ValueError("Please select between 1 and 10 rooms.")

        if guests < number_of_rooms:
            raise ValueError(
                "Each selected room must have at least one guest."
            )

        cursor.execute("""
            SELECT
                h.hotel_id,
                h.hotel_name,
                c.city_name,
                hp.peak_price,
                hp.off_peak_price
            FROM hotels h
            JOIN cities c ON h.city_id = c.city_id
            JOIN hotel_pricing hp ON c.city_id = hp.city_id
            WHERE h.hotel_id = %s
        """, (hotel_id,))

        hotel = cursor.fetchone()

        if hotel is None:
            raise ValueError("Hotel not found.")

        cursor.execute("""
            SELECT
                room_type_id,
                type_name,
                price_multiplier,
                max_guests
            FROM room_types
            WHERE room_type_id = %s
        """, (room_type_id,))

        room_type = cursor.fetchone()

        if room_type is None:
            raise ValueError("Room type not found.")

        if guests > number_of_rooms * room_type['max_guests']:
            raise ValueError("Too many guests for the selected rooms.")

        peak_months = [4, 5, 6, 7, 8, 11, 12]

        if check_in.month in peak_months:
            standard_rate = float(hotel['peak_price'])
        else:
            standard_rate = float(hotel['off_peak_price'])

        room_rate = (
            standard_rate * float(room_type['price_multiplier'])
        )

        guest_counts = []
        remaining_guests = guests

        for i in range(number_of_rooms):

            guests_in_room = min(
                room_type['max_guests'],
                remaining_guests - (number_of_rooms - i - 1)
            )

            guest_counts.append(guests_in_room)
            remaining_guests -= guests_in_room

        room_rates = []

        for room_guests in guest_counts:

            extra_charge = 0

            if (
                room_type['type_name'] == 'Double'
                and room_guests == 2
            ):
                extra_charge = standard_rate * 0.10

            room_rates.append(room_rate + extra_charge)

        subtotal = sum(room_rates) * nights

        if 80 <= days_in_advance <= 90:
            discount_percentage = 30
        elif 60 <= days_in_advance <= 79:
            discount_percentage = 20
        elif 45 <= days_in_advance <= 59:
            discount_percentage = 10
        else:
            discount_percentage = 0

        discount = subtotal * discount_percentage / 100
        total_price = subtotal - discount

        # Find available rooms and lock them during booking.
        # The database transaction has already started through
        # the earlier database queries on this connection.

        cursor.execute("""
            SELECT r.room_id
            FROM rooms r
            WHERE r.hotel_id = %s
            AND r.room_type_id = %s
            AND r.status = 'available'
            AND NOT EXISTS (
                SELECT 1
                FROM booking_rooms br
                JOIN bookings b ON br.booking_id = b.booking_id
                WHERE br.room_id = r.room_id
                AND b.booking_status = 'confirmed'
                AND b.check_in < %s
                AND b.check_out > %s
            )
            ORDER BY r.room_id
            LIMIT %s
            FOR UPDATE
        """, (
            hotel_id,
            room_type_id,
            check_out,
            check_in,
            number_of_rooms
        ))

        available_rooms = cursor.fetchall()

        if len(available_rooms) < number_of_rooms:
            raise ValueError(
                "Not enough rooms are available for these dates."
            )

        booking_reference = (
            "WH" + secrets.token_hex(5).upper()
        )

        # Save booking

        cursor.execute("""
            INSERT INTO bookings (
                booking_reference,
                user_id,
                check_in,
                check_out,
                total_guests,
                number_of_rooms,
                subtotal,
                discount_amount,
                total_price,
                currency_code,
                booking_status
            )
            VALUES (
                %s, %s, %s, %s, %s, %s, %s, %s, %s,
                'GBP', 'confirmed'
            )
        """, (
            booking_reference,
            session['user_id'],
            check_in,
            check_out,
            guests,
            number_of_rooms,
            subtotal,
            discount,
            total_price
        ))

        booking_id = cursor.lastrowid

        # Save selected rooms

        for i, room in enumerate(available_rooms):

            cursor.execute("""
                INSERT INTO booking_rooms (
                    booking_id,
                    room_id,
                    guests,
                    nightly_rate
                )
                VALUES (%s, %s, %s, %s)
            """, (
                booking_id,
                room['room_id'],
                guest_counts[i],
                room_rates[i]
            ))

        # Save simulated payment

        cursor.execute("""
            INSERT INTO payments (
                booking_id,
                amount,
                payment_method,
                payment_status
            )
            VALUES (%s, %s, %s, %s)
        """, (
            booking_id,
            total_price,
            'Simulated Payment',
            'successful'
        ))

        # Commit all booking changes

        connection.commit()

        return f"""
            <h1>Booking Successful!</h1>

            <p>Your booking reference is:
            {booking_reference}</p>

            <p>Total paid: £{total_price:.2f}</p>

            <a href="/my-bookings">
                View My Bookings
            </a>
        """

    except Exception as error:

        connection.rollback()

        return f"""
            <h2>Booking Could Not Be Completed</h2>

            <p>{error}</p>

            <a href="/booking">
                Try Again
            </a>
        """

    finally:
        cursor.close()
        connection.close()


# =====================================
# RUN FLASK APPLICATION
# =====================================

if __name__ == '__main__':
    app.run(debug=True)
