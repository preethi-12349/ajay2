import os
import cv2
import face_recognition
import numpy as np
import pickle
from flask import Flask, render_template, request, redirect, url_for, flash, jsonify
from models import db, Student, Attendance
from datetime import datetime
from werkzeug.utils import secure_filename

app = Flask(__name__)
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///attendance.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.config['UPLOAD_FOLDER'] = os.path.join('static', 'uploads')
app.secret_key = 'supersecretkey'

if not os.path.exists(app.config['UPLOAD_FOLDER']):
    os.makedirs(app.config['UPLOAD_FOLDER'])

db.init_app(app)

with app.app_context():
    db.create_all()

@app.route('/')
def index():
    students = Student.query.all()
    return render_template('index.html', students=students)

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        name = request.form['name']
        student_id = request.form['student_id']
        file = request.files['photo']

        if file:
            filename = secure_filename(f"{student_id}_{file.filename}")
            filepath = os.path.join(app.config['UPLOAD_FOLDER'], filename)
            file.save(filepath)

            # Load the image and find face encoding
            image = face_recognition.load_image_file(filepath)
            encodings = face_recognition.face_encodings(image)

            if len(encodings) > 0:
                face_encoding = encodings[0]
                new_student = Student(
                    name=name,
                    student_id=student_id,
                    face_encoding=face_encoding,
                    photo_path=filepath
                )
                db.session.add(new_student)
                db.session.commit()
                flash(f'Student {name} registered successfully!', 'success')
            else:
                flash('No face detected in the image. Please try again.', 'danger')
                os.remove(filepath)
            
            return redirect(url_for('index'))
            
    return render_template('register.html')

@app.route('/attendance', methods=['GET', 'POST'])
def take_attendance():
    if request.method == 'POST':
        file = request.files['photo']
        if file:
            temp_path = os.path.join(app.config['UPLOAD_FOLDER'], 'temp_attendance.jpg')
            file.save(temp_path)
            
            # Load current image
            image = face_recognition.load_image_file(temp_path)
            face_locations = face_recognition.face_locations(image)
            face_encodings = face_recognition.face_encodings(image, face_locations)

            # Get all students and their encodings
            all_students = Student.query.all()
            known_encodings = [s.face_encoding for s in all_students]
            known_ids = [s.student_id for s in all_students]

            recognized_students = []
            for face_encoding in face_encodings:
                matches = face_recognition.compare_faces(known_encodings, face_encoding)
                face_distances = face_recognition.face_distance(known_encodings, face_encoding)
                
                if matches and any(matches):
                    best_match_index = np.argmin(face_distances)
                    if matches[best_match_index]:
                        student_id = known_ids[best_match_index]
                        student = Student.query.filter_by(student_id=student_id).first()
                        
                        # Avoid duplicate attendance within 1 hour
                        recent_attendance = Attendance.query.filter(
                            Attendance.student_id == student_id,
                            Attendance.timestamp >= datetime.utcnow().replace(minute=0, second=0, microsecond=0)
                        ).first()

                        if not recent_attendance:
                            new_attendance = Attendance(student_id=student_id)
                            db.session.add(new_attendance)
                            recognized_students.append(student.name)
            
            db.session.commit()
            os.remove(temp_path)

            if recognized_students:
                flash(f'Attendance marked for: {", ".join(recognized_students)}', 'success')
            else:
                flash('No recognized students found.', 'warning')
            
            return redirect(url_for('logs'))

    return render_template('attendance.html')

@app.route('/logs')
def logs():
    logs = Attendance.query.order_by(Attendance.timestamp.desc()).all()
    return render_template('logs.html', logs=logs)

if __name__ == '__main__':
    app.run(debug=True)
