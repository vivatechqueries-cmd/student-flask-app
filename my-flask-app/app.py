from flask import Flask, request, render_template, redirect, url_for, send_file
import sqlite3
from datetime import datetime
import pywhatkit as kit
import threading
import pandas as pd
import os

app = Flask(__name__)

DB_FILE = 'students.db'
EXCEL_FILE = 'students.xlsx'
TXT_FILE = 'message_logs.txt'


# -------------------- Initialize database --------------------
def init_db():
    with sqlite3.connect(DB_FILE) as conn:
        c = conn.cursor()
        c.execute('''CREATE TABLE IF NOT EXISTS students
                     (roll_number TEXT PRIMARY KEY,
                      student_name TEXT,
                      parent_name TEXT,
                      student_phone TEXT,
                      parent_phone TEXT)''')
        c.execute('''CREATE TABLE IF NOT EXISTS sms_logs
                     (id INTEGER PRIMARY KEY AUTOINCREMENT,
                      roll_number TEXT,
                      parent_phone TEXT,
                      status TEXT,
                      timestamp TEXT)''')
        conn.commit()

    # Load Excel data into DB
    if os.path.exists(EXCEL_FILE):
        df = pd.read_excel(EXCEL_FILE)
        with sqlite3.connect(DB_FILE) as conn:
            c = conn.cursor()
            for _, row in df.iterrows():
                c.execute('INSERT OR REPLACE INTO students VALUES (?, ?, ?, ?, ?)',
                          (row['roll_number'], row['student_name'], row['parent_name'],
                           row['student_phone'], row['parent_phone']))
            conn.commit()
        print(f"✅ Loaded {len(df)} students from {EXCEL_FILE}")
    else:
        print(f"⚠️ Excel file {EXCEL_FILE} not found. Please create it with student records.")

    # Ensure TXT file exists
    if not os.path.exists(TXT_FILE):
        open(TXT_FILE, 'w').close()


# -------------------- Save record to TXT --------------------
def save_record_to_txt(student_name, roll_number, parent_phone, timestamp):
    file_path = os.path.join(os.getcwd(), TXT_FILE)
    with open(file_path, 'a') as f:
        f.write(f"Student Name: {student_name}\n")
        f.write(f"Roll Number: {roll_number}\n")
        f.write(f"Parent Phone: {parent_phone}\n")
        f.write(f"Date & Time: {timestamp}\n")
        f.write("-" * 30 + "\n")


# -------------------- Send WhatsApp message --------------------
def send_whatsapp(parent_phone, message, roll_number, student_name):
    try:
        kit.sendwhatmsg_instantly(f"+91{str(parent_phone)[-10:]}", message,
                                  wait_time=2, tab_close=True)
        status = "Sent"
    except Exception as e:
        print(f"⚠️ WhatsApp sending error: {e}")
        status = "Failed"

    timestamp = datetime.now().strftime('%Y-%m-%d %H:%M:%S')

    # Log to DB
    with sqlite3.connect(DB_FILE) as conn:
        c = conn.cursor()
        c.execute('INSERT INTO sms_logs (roll_number, parent_phone, status, timestamp) VALUES (?, ?, ?, ?)',
                  (roll_number, parent_phone, status, timestamp))
        conn.commit()

    # Save to TXT
    save_record_to_txt(student_name, roll_number, parent_phone, timestamp)


# -------------------- Routes --------------------
@app.route('/')
def index():
    message = request.args.get('message')
    return render_template('index.html', message=message)


@app.route('/scan', methods=['POST'])
def scan():
    roll_number_input = request.form.get('roll_number')

    # Normalize input to R0001 format if number
    try:
        num = int(roll_number_input)
        roll_number = f"R{num:04d}"
    except ValueError:
        roll_number = roll_number_input.strip().upper()

    with sqlite3.connect(DB_FILE) as conn:
        c = conn.cursor()

        # Check if message already sent
        c.execute('SELECT * FROM sms_logs WHERE roll_number=? ORDER BY timestamp DESC LIMIT 1', (roll_number,))
        last_log = c.fetchone()
        if last_log and last_log[3] == "Sent":
            return redirect(url_for('index', message=f"Message already sent to roll {roll_number}"))

        # Fetch student
        c.execute('SELECT student_name, parent_name, parent_phone FROM students WHERE roll_number=?', (roll_number,))
        student = c.fetchone()

        if student:
            student_name, parent_name, parent_phone = student
            message_text = (f"Dear {parent_name}, your ward {student_name} "
                            f"(Roll No: {roll_number}) has left the college at "
                            f"{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}.")

            threading.Thread(target=send_whatsapp,
                             args=(parent_phone, message_text, roll_number, student_name)).start()

            return redirect(url_for('index',
                                    message=f"WhatsApp message is being sent to {parent_phone} for {student_name}"))
        else:
            return redirect(url_for('index', message="Student not found"))


@app.route('/download')
def download():
    file_path = os.path.join(os.getcwd(), TXT_FILE)
    return send_file(file_path, as_attachment=False)


# -------------------- Run App --------------------
if __name__ == '__main__':
    init_db()
    app.run(debug=True, host='0.0.0.0')
if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=False)

