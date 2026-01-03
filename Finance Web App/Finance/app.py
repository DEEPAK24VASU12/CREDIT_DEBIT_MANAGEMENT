import os
from flask import Flask, render_template, request, redirect, url_for, jsonify
import mysql.connector
from mysql.connector import Error as MySQLError
from dotenv import load_dotenv
from datetime import datetime
from flask import flash

app = Flask(__name__)

# Load environment variables FIRST
load_dotenv() 

###############
# Utility function to get the primary key of a table (assume first column)
def get_primary_key(table):
    conn = get_db_connection()
    if not conn:
        return None
    cursor = conn.cursor(dictionary=True)
    cursor.execute(f"SHOW COLUMNS FROM {table}")
    cols = cursor.fetchall()
    cursor.close()
    conn.close()
    return cols[0]['Field']  # First column as primary key
###############

# --- Database Connection Configuration ---
def get_db_connection():
    """
    Establishes a connection to the MySQL database using environment variables.
    Requires DB_HOST, DB_USER, DB_PASSWORD, and DB_DATABASE to be set in the .env file.
    """
    host = os.getenv("DB_HOST")
    user = os.getenv("DB_USER")
    password = os.getenv("DB_PASSWORD")
    database = os.getenv("DB_DATABASE")

    if not all([host, user, password, database]):
        print("ERROR: Database credentials missing from environment variables (.env file).")
        return None

    try:
        conn = mysql.connector.connect(
            host=host,
            user=user,
            password=password,
            database=database
        )
        return conn
    except MySQLError as err:
        print(f"Error connecting to MySQL! Details: {err}")
        return None


# --- Application Routes ---

@app.route('/')
def dashboard():
    """
    Renders the main dashboard page, fetching recent expenses (unfiltered, always top 10).
    """
    conn = get_db_connection()
    expenses = []
    if conn:
        cursor = conn.cursor(dictionary=True)
        cursor.execute("""
            SELECT e.expense_id, e.date, e.amount, e.description, c.name as category_name 
            FROM expenses e
            JOIN categories c ON e.category_id = c.category_id
            ORDER BY e.date DESC, e.expense_id DESC 
            LIMIT 10
        """)
        expenses = cursor.fetchall()
        
        cursor.close()
        conn.close()
        
    return render_template('index.html', expenses=expenses)


@app.route('/api/dashboard_data')
def dashboard_data():
    """
    API endpoint to fetch aggregated expense and income data for the dashboard charts (JSON format).
    """
    conn = get_db_connection()
    if not conn:
        return jsonify({'error': 'Database connection failed'}), 500

    cursor = conn.cursor(dictionary=True)
    
    # Get filters from URL query parameters (YYYY-MM)
    filter_month_str = request.args.get('month') 
    
    # Set DEFAULT filter to Current Month
    if not filter_month_str:
        filter_month_str = datetime.now().strftime('%Y-%m')

    # --- Robust Date Range Calculation (Start and End of the Month) ---
    try:
        year, month = map(int, filter_month_str.split('-'))
        start_date = datetime(year, month, 1).strftime('%Y-%m-%d')
        
        if month == 12:
            end_date = datetime(year + 1, 1, 1).strftime('%Y-%m-%d')
        else:
            end_date = datetime(year, month + 1, 1).strftime('%Y-%m-%d')
            
    except ValueError:
        filter_month_str = datetime.now().strftime('%Y-%m')
        year, month = map(int, filter_month_str.split('-'))
        start_date = datetime(year, month, 1).strftime('%Y-%m-%d')
        if month == 12:
            end_date = datetime(year + 1, 1, 1).strftime('%Y-%m-%d')
        else:
            end_date = datetime(year, month + 1, 1).strftime('%Y-%m-%d')


    # Filter conditions for expenses
    where_sql = "WHERE e.date >= %s AND e.date < %s"
    execute_params = (start_date, end_date)
    
    # Category Breakdown Query
    category_query = f"""
        SELECT c.name as category, COALESCE(SUM(e.amount), 0) as total_spent
        FROM expenses e
        JOIN categories c ON e.category_id = c.category_id
        {where_sql}
        GROUP BY c.name
        ORDER BY total_spent DESC;
    """
    cursor.execute(category_query, execute_params)
    category_data = cursor.fetchall()
    
    # Recent Transactions Query (Filtered)
    recent_expenses_query = f"""
        SELECT 
            e.date, e.amount, e.description, c.name AS category_name
        FROM expenses e
        JOIN categories c ON e.category_id = c.category_id
        {where_sql}
        ORDER BY e.date DESC, e.expense_id DESC
        LIMIT 10
    """
    cursor.execute(recent_expenses_query, execute_params)
    recent_expenses = cursor.fetchall()
    
    # Convert date objects to strings for JSON serialization
    for expense in recent_expenses:
        expense['date'] = expense['date'].strftime('%Y-%m-%d')
        
    # Monthly Spending Trend (Expenses) 
    cursor.execute("""
        SELECT 
            DATE_FORMAT(date, '%Y-%m') as month_year,
            SUM(amount) as total_spent
        FROM expenses
        GROUP BY month_year
        ORDER BY month_year ASC;
    """)
    monthly_expense_data = cursor.fetchall()

    # Monthly Income Data - UNFILTERED
    cursor.execute("""
        SELECT month_year, amount
        FROM income
        ORDER BY month_year ASC;
    """)
    income_data = cursor.fetchall()

    cursor.close()
    conn.close()
    
    # Return all data structures (filtered and unfiltered)
    return jsonify({
        'monthly_expense_data': monthly_expense_data,
        'category_data': category_data,             
        'income_data': income_data,                 
        'recent_expenses': recent_expenses          
    })


# --- Other Application Routes ---

@app.route('/add_expense', methods=['GET', 'POST'])
def add_expense():
    conn = get_db_connection()
    if not conn:
        return "Database connection error", 500

    cursor = conn.cursor(dictionary=True)
    cursor.execute("SELECT category_id, name FROM categories ORDER BY name")
    categories = cursor.fetchall()
    
    if request.method == 'POST':
        date = request.form['date']
        amount = request.form['amount']
        description = request.form['description']
        category_id = request.form['category_id']
        
        if not date or not amount or not category_id:
            cursor.close()
            conn.close()
            return render_template('add_expense.html', categories=categories, error="Missing required fields.")

        try:
            sql = "INSERT INTO expenses (date, amount, description, category_id) VALUES (%s, %s, %s, %s)"
            val = (date, amount, description, category_id)
            cursor.execute(sql, val)
            conn.commit()

            # Success message stays inside the try block
            success_msg = "Expense saved successfully!"
            # Optionally, clear the form by passing empty values
            return render_template('add_expense.html', categories=categories, success=success_msg)

        except MySQLError as err:
            print(f"Error inserting expense: {err}")
            return render_template('add_expense.html', categories=categories, error=f"Database error: {err}")

        finally:
            cursor.close()
            conn.close()

    # GET request: Render the form
    cursor.close()
    conn.close()
    return render_template('add_expense.html', categories=categories)


@app.route('/add_income', methods=['GET', 'POST'])
def add_income():
    conn = get_db_connection()
    if not conn:
        return "Database connection error", 500

    cursor = conn.cursor(dictionary=True)
    error = None

    # Handle save / update
    if request.method == 'POST':
        month_year = request.form['month_year']
        amount = request.form['amount']

        try:
            sql = "REPLACE INTO income (month_year, amount) VALUES (%s, %s)"
            cursor.execute(sql, (month_year, amount))
            conn.commit()
        except MySQLError as err:
            error = f"Database error: {err}"

    # Fetch all income rows for listing
    cursor.execute("SELECT * FROM income ORDER BY month_year DESC")
    income_list = cursor.fetchall()

    cursor.close()
    conn.close()

    return render_template("add_income.html", income_list=income_list, error=error)


# --- Route to Edit Expense ---
@app.route('/edit_expense/<int:expense_id>', methods=['GET', 'POST'])
def edit_expense(expense_id):
    conn = get_db_connection()
    if not conn:
        return "Database connection error", 500

    cursor = conn.cursor(dictionary=True)
    error = None
    
    # Fetch all categories for the dropdown
    cursor.execute("SELECT category_id, name FROM categories ORDER BY name")
    categories = cursor.fetchall()
    
    if request.method == 'POST':
        # --- Handle POST (Form Submission) ---
        date = request.form['date']
        amount = request.form['amount']
        description = request.form['description']
        category_id = request.form['category_id']
        
        if not date or not amount or not category_id:
            error = "Missing required fields."
            # Refetch the expense data to render the form again with the error
            cursor.execute("""
                SELECT e.*, c.name as category_name FROM expenses e
                JOIN categories c ON e.category_id = c.category_id
                WHERE e.expense_id = %s
            """, (expense_id,))
            expense = cursor.fetchone()
            cursor.close()
            conn.close()
            return render_template('edit_expense.html', expense=expense, categories=categories, error=error)


        try:
            sql = """
                UPDATE expenses 
                SET date = %s, amount = %s, description = %s, category_id = %s
                WHERE expense_id = %s
            """
            val = (date, amount, description, category_id, expense_id)
            cursor.execute(sql, val)
            conn.commit()
            
            # Redirect back to the main management page after success
            return redirect(url_for('manage_expenses')) 
        
        except MySQLError as err:
            error = f"Database error: {err}"
        finally:
            cursor.close()
            conn.close()
            if error:
                # If there was a database error, re-render the edit page with the error
                cursor = conn.cursor(dictionary=True)
                cursor.execute("""
                    SELECT e.*, c.name as category_name FROM expenses e
                    JOIN categories c ON e.category_id = c.category_id
                    WHERE e.expense_id = %s
                """, (expense_id,))
                expense = cursor.fetchone()
                cursor.close()
                conn.close()
                return render_template('edit_expense.html', expense=expense, categories=categories, error=error)

    else:
        # --- Handle GET (Display Form) ---
        cursor.execute("""
            SELECT e.*, c.name as category_name FROM expenses e
            JOIN categories c ON e.category_id = c.category_id
            WHERE e.expense_id = %s
        """, (expense_id,))
        expense = cursor.fetchone()
        
        cursor.close()
        conn.close()
        
        if not expense:
            return "Expense not found", 404

        return render_template('edit_expense.html', expense=expense, categories=categories, error=error)

# --- UPDATED Route to Display All Expenses for Management with Filtering ---
@app.route('/manage_expenses')
def manage_expenses():
    conn = get_db_connection()
    expenses = []
    
    # Get filters from URL query parameters
    filter_month_str = request.args.get('month') 
    filter_year_str = request.args.get('year') 

    current_date = datetime.now()
    
    # Set DEFAULT filter to Current Month/Year
    if not filter_year_str or not filter_year_str.isdigit():
        filter_year = current_date.year
    else:
        filter_year = int(filter_year_str)

    if not filter_month_str or not filter_month_str.isdigit() or not 1 <= int(filter_month_str) <= 12:
        filter_month = current_date.month
    else:
        filter_month = int(filter_month_str)

    # Calculate date range for filtering
    try:
        # Start date: 1st of the selected month
        start_date = datetime(filter_year, filter_month, 1).strftime('%Y-%m-%d')
        
        # End date: 1st of the next month (exclusive)
        if filter_month == 12:
            end_date = datetime(filter_year + 1, 1, 1).strftime('%Y-%m-%d')
        else:
            end_date = datetime(filter_year, filter_month + 1, 1).strftime('%Y-%m-%d')
            
        
        filter_label = datetime(filter_year, filter_month, 1).strftime('%B %Y')

    except ValueError:
        # Fallback to current date if parsing fails
        filter_year = current_date.year
        filter_month = current_date.month
        start_date = current_date.strftime('%Y-%m-01')
        end_date = datetime(current_date.year, current_date.month % 12 + 1, 1).strftime('%Y-%m-%d')
        filter_label = current_date.strftime('%B %Y')


    if conn:
        cursor = conn.cursor(dictionary=True)
        sql = f"""
            SELECT e.expense_id, e.date, e.amount, e.description, c.name as category_name 
            FROM expenses e
            JOIN categories c ON e.category_id = c.category_id
            WHERE e.date >= %s AND e.date < %s
            ORDER BY e.date DESC, e.expense_id DESC
        """
        execute_params = (start_date, end_date)
        cursor.execute(sql, execute_params)
        expenses = cursor.fetchall()
        
        cursor.close()
        conn.close()
        
    return render_template(
        'manage_expenses.html', 
        expenses=expenses,
        current_month=filter_month,
        current_year=filter_year,
        filter_label=filter_label,
        now_func=datetime.now # <-- FIX: Pass datetime.now to the template
    )

@app.route('/investments')
def investments():
    conn = get_db_connection()
    investments = []
    total = 0

    month = request.args.get('month')
    if not month:
        month = datetime.now().strftime('%Y-%m')

    year, mon = map(int, month.split('-'))
    start_date = f"{year}-{mon:02d}-01"

    if mon == 12:
        end_date = f"{year+1}-01-01"
    else:
        end_date = f"{year}-{mon+1:02d}-01"

    pie_data = []
    trend_data = []

    if conn:
        cursor = conn.cursor(dictionary=True)

        # Table data
        cursor.execute("""
            SELECT date, amount, description
            FROM expenses
            WHERE category_id = 1
            AND date >= %s AND date < %s
            ORDER BY date DESC
        """, (start_date, end_date))
        investments = cursor.fetchall()

        # Total
        cursor.execute("""
            SELECT COALESCE(SUM(amount),0) as total
            FROM expenses
            WHERE category_id = 1
            AND date >= %s AND date < %s
        """, (start_date, end_date))
        total = cursor.fetchone()['total']

        # Pie chart
        cursor.execute("""
            SELECT description, SUM(amount) as total
            FROM expenses
            WHERE category_id = 1
            AND date >= %s AND date < %s
            GROUP BY description
        """, (start_date, end_date))
        pie_data = cursor.fetchall()

        # 📈 Monthly consistency graph (last 6 months)
        cursor.execute("""
            SELECT DATE_FORMAT(date, '%Y-%m') as month, SUM(amount) as total
            FROM expenses
            WHERE category_id = 1
            GROUP BY DATE_FORMAT(date, '%Y-%m')
            ORDER BY month
        """)
        trend_data = cursor.fetchall()
        trend_data.reverse()  # to show old → new

        cursor.close()
        conn.close()

    return render_template(
        "investments.html",
        investments=investments,
        total=total,
        month=month,
        pie_data=pie_data,
        trend_data=trend_data
    )
##########################DBDATA##############
# --- View All Data ---
@app.route('/view_all_data', methods=['GET'])
def view_all_data():
    conn = get_db_connection()
    if not conn:
        return "Database connection error", 500

    cursor = conn.cursor(dictionary=True)
    tables = ['categories', 'expenses', 'income']
    data = {}
    primary_keys = {}
    error = None

    try:
        for table in tables:
            cursor.execute(f"SELECT * FROM {table} ORDER BY 1 DESC")
            data[table] = cursor.fetchall()
            primary_keys[table] = get_primary_key(table)
    except MySQLError as err:
        error = f"Database error: {err}"

    cursor.close()
    conn.close()
    return render_template("view_all_data.html", tables=tables, data=data, primary_keys=primary_keys, error=error)


# --- Add Record ---
@app.route('/add/<table>', methods=['GET', 'POST'])
def add_record(table):
    conn = get_db_connection()
    if not conn:
        return "Database connection error", 500
    cursor = conn.cursor(dictionary=True)
    error = None

    # Get columns dynamically (skip PK)
    cursor.execute(f"SHOW COLUMNS FROM {table}")
    columns = [row['Field'] for row in cursor.fetchall()]
    primary_key = columns[0]
    columns = [col for col in columns if col != primary_key]

    if request.method == 'POST':
        values = [request.form.get(col) for col in columns]
        placeholders = ','.join(['%s']*len(columns))
        try:
            cursor.execute(f"INSERT INTO {table} ({','.join(columns)}) VALUES ({placeholders})", values)
            conn.commit()
            return redirect(url_for('view_all_data'))
        except MySQLError as err:
            error = f"Database error: {err}"

    cursor.close()
    conn.close()
    return render_template('edit_add_record.html', table=table, columns=columns, record=None, error=error, action='Add')


# --- Edit Record ---
@app.route('/edit/<table>/<int:record_id>', methods=['GET', 'POST'])
def edit_record(table, record_id):
    conn = get_db_connection()
    if not conn:
        return "Database connection error", 500
    cursor = conn.cursor(dictionary=True)
    error = None

    primary_key = get_primary_key(table)

    # Fetch record
    cursor.execute(f"SELECT * FROM {table} WHERE {primary_key} = %s", (record_id,))
    record = cursor.fetchone()

    # Get editable columns (exclude PK)
    cursor.execute(f"SHOW COLUMNS FROM {table}")
    columns = [row['Field'] for row in cursor.fetchall() if row['Field'] != primary_key]

    if request.method == 'POST':
        values = [request.form.get(col) for col in columns]
        set_clause = ', '.join([f"{col}=%s" for col in columns])
        try:
            cursor.execute(f"UPDATE {table} SET {set_clause} WHERE {primary_key}=%s", values + [record_id])
            conn.commit()
            return redirect(url_for('view_all_data'))
        except MySQLError as err:
            error = f"Database error: {err}"

    cursor.close()
    conn.close()
    return render_template('edit_add_record.html', table=table, columns=columns, record=record, error=error, action='Edit')


# --- Delete Record ---
@app.route('/delete/<table>/<int:record_id>', methods=['POST'])
def delete_record(table, record_id):
    conn = get_db_connection()
    if not conn:
        return "Database connection error", 500
    cursor = conn.cursor()
    primary_key = get_primary_key(table)
    try:
        cursor.execute(f"DELETE FROM {table} WHERE {primary_key}=%s", (record_id,))
        conn.commit()
    except MySQLError as err:
        flash(f"Error deleting record: {err}", "danger")
    finally:
        cursor.close()
        conn.close()
    return redirect(url_for('view_all_data'))

#####RESET DB#####
@app.route('/delete_all_data', methods=['POST'])
def delete_all_data():
    conn = get_db_connection()
    if not conn:
        return "Database connection error", 500

    cursor = conn.cursor()
    tables = ['expenses', 'income', 'categories']  # adjust your table list

    try:
        # Disable foreign key checks to allow deletion
        cursor.execute("SET FOREIGN_KEY_CHECKS = 0;")
        for table in tables:
            cursor.execute(f"DELETE FROM {table};")  # delete all rows
            cursor.execute(f"ALTER TABLE {table} AUTO_INCREMENT = 1;")  # reset PK auto_increment
        cursor.execute("SET FOREIGN_KEY_CHECKS = 1;")
        conn.commit()
    except MySQLError as err:
        conn.rollback()
        return f"Error deleting data: {err}", 500
    finally:
        cursor.close()
        conn.close()

    return redirect(url_for('view_all_data'))

#####RESET DB####

################ DB ADMIN PAGE ################
@app.route('/manage_categories', methods=['GET', 'POST'])
def manage_categories():
    conn = get_db_connection()
    if not conn:
        return "Database connection error", 500

    cursor = conn.cursor(dictionary=True)
    error = None

    if request.method == 'POST':
        action = request.form.get('action')
        category_name = request.form.get('name')
        category_id = request.form.get('category_id')

        try:
            if action == 'add' and category_name:
                sql = "INSERT INTO categories (name) VALUES (%s)"
                cursor.execute(sql, (category_name,))
                conn.commit()

            elif action == 'edit' and category_id and category_name:
                sql = "UPDATE categories SET name = %s WHERE category_id = %s"
                cursor.execute(sql, (category_name, category_id))
                conn.commit()
            
            elif action == 'delete' and category_id:
                cursor.execute("SELECT COUNT(*) as count FROM expenses WHERE category_id = %s", (category_id,))
                if cursor.fetchone()['count'] > 0:
                    error = "Cannot delete category: It has existing expenses linked to it."
                else:
                    sql = "DELETE FROM categories WHERE category_id = %s"
                    cursor.execute(sql, (category_id,))
                    conn.commit()

        except mysql.connector.IntegrityError:
            error = "Category name already exists."
        except MySQLError as err:
            error = f"Database error during POST: {err}"
        
    # Fetch all categories to display in the table
    cursor.execute("SELECT * FROM categories ORDER BY name")
    categories = cursor.fetchall()
    
    cursor.close()
    conn.close()
    return render_template('manage_categories.html', categories=categories, error=error)


if __name__ == '__main__':
    app.run(debug=True,host='0.0.0.0')