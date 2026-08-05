name=db/models.py
from datetime import datetime
from sqlalchemy import Column, Integer, String, Boolean, Time, DateTime, ForeignKey, Text
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import relationship

Base = declarative_base()

class Employee(Base):
    __tablename__ = "employees"
    id = Column(Integer, primary_key=True)
    tg_id = Column(String, unique=True, index=True)
    name = Column(String, nullable=False)
    start_time = Column(String)  # 'HH:MM'
    end_time = Column(String)
    face_token = Column(String, nullable=True)
    face_image_file_id = Column(String, nullable=True)
    active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)

class Attendance(Base):
    __tablename__ = "attendance"
    id = Column(Integer, primary_key=True)
    employee_id = Column(Integer, ForeignKey("employees.id"), nullable=True)
    date = Column(DateTime, default=datetime.utcnow)
    checkin_ts = Column(DateTime, nullable=True)
    checkin_file_id = Column(String, nullable=True)
    checkout_ts = Column(DateTime, nullable=True)
    checkout_file_id = Column(String, nullable=True)
    duration_minutes = Column(Integer, default=0)
    paid_hours = Column(Integer, default=0)
    overtime_hours = Column(Integer, default=0)
    amount_paid = Column(Integer, default=0)
    penalty = Column(Integer, default=0)
    notes = Column(Text, nullable=True)

class Admin(Base):
    __tablename__ = "admins"
    id = Column(Integer, primary_key=True)
    tg_id = Column(String, unique=True)
    name = Column(String, nullable=True)

class PendingApproval(Base):
    __tablename__ = "pending_approvals"
    id = Column(Integer, primary_key=True)
    requester_tg_id = Column(String, nullable=False)
    video_file_id = Column(String, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)
    processed = Column(Boolean, default=False)
    processed_by = Column(String, nullable=True)