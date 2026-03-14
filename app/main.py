from __future__ import annotations

import os
import time
import uuid
from datetime import datetime
from pathlib import Path

import qrcode
from fastapi import Depends, FastAPI, Form, HTTPException, Request
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlalchemy import DateTime, Integer, String, create_engine, func, select
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, sessionmaker

APP_NAME = os.getenv("APP_NAME", "Lido EasyPanel Postgres")
DATABASE_URL = os.getenv("DATABASE_URL", "postgresql://lido:lido@localhost:5432/lido")
BASE_DIR = Path(__file__).resolve().parent.parent
QR_DIR = BASE_DIR / "qrcodes"
QR_DIR.mkdir(exist_ok=True)

engine = create_engine(DATABASE_URL, pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)

app = FastAPI(title=APP_NAME)
templates = Jinja2Templates(directory=str(Path(__file__).resolve().parent / "templates"))


class Base(DeclarativeBase):
    pass


class Customer(Base):
    __tablename__ = "customers"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(150))
    email: Mapped[str] = mapped_column(String(160), unique=True)
    phone: Mapped[str] = mapped_column(String(50), default="")
    wallet_balance: Mapped[int] = mapped_column(Integer, default=0)


class Structure(Base):
    __tablename__ = "structures"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    code: Mapped[str] = mapped_column(String(50), unique=True)
    type: Mapped[str] = mapped_column(String(50))
    zone: Mapped[str] = mapped_column(String(100), default="")
    status: Mapped[str] = mapped_column(String(30), default="available")


class Booking(Base):
    __tablename__ = "bookings"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, index=True)
    customer_name: Mapped[str] = mapped_column(String(150))
    structure_code: Mapped[str] = mapped_column(String(50))
    booking_type: Mapped[str] = mapped_column(String(50), default="daily")
    status: Mapped[str] = mapped_column(String(30), default="confirmed")
    qr_path: Mapped[str] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class WalletTransaction(Base):
    __tablename__ = "wallet_transactions"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    customer_name: Mapped[str] = mapped_column(String(150))
    amount: Mapped[int] = mapped_column(Integer)
    type: Mapped[str] = mapped_column(String(50))
    description: Mapped[str] = mapped_column(String(255), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class Event(Base):
    __tablename__ = "events"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(150))
    date: Mapped[str] = mapped_column(String(50), default="")
    price: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[str] = mapped_column(String(30), default="active")


def init_db():
    last_error = None
    for _ in range(20):
        try:
            Base.metadata.create_all(bind=engine)
            with SessionLocal() as db:
                first_customer = db.scalar(select(Customer).limit(1))
                if not first_customer:
                    db.add_all([
                        Customer(name="Mario Rossi", email="mario@email.com", phone="+39333111222", wallet_balance=50),
                        Customer(name="Giulia Verdi", email="giulia@email.com", phone="+39333777666", wallet_balance=80),
                        Customer(name="Luca Bianchi", email="luca@email.com", phone="+39333999888", wallet_balance=30),
                    ])
                    structures = []
                    for i in range(1, 21):
                        zone = "Prima fila" if i <= 10 else "Seconda fila"
                        status = "booked" if i in (3, 7) else "available"
                        structures.append(Structure(code=f"U{i}", type="umbrella", zone=zone, status=status))
                    structures += [
                        Structure(code="C1", type="cabin", zone="Zona cabine", status="available"),
                        Structure(code="P1", type="parking", zone="Parcheggio auto", status="available"),
                        Structure(code="P2", type="parking", zone="Parcheggio moto", status="available"),
                    ]
                    db.add_all(structures)
                    db.add(Event(name="Sunset Party", date="2026-07-15 19:00", price=20, status="active"))
                    db.add(Event(name="DJ Night", date="2026-08-15 22:00", price=35, status="active"))
                    db.add(WalletTransaction(customer_name="Mario Rossi", amount=100, type="recharge", description="Ricarica iniziale"))
                    db.commit()
            return
        except OperationalError as e:
            last_error = e
            time.sleep(2)
    raise last_error

init_db()

app.mount("/static", StaticFiles(directory=str(Path(__file__).resolve().parent / "static")), name="static")
app.mount("/qrcodes", StaticFiles(directory=str(QR_DIR)), name="qrcodes")


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def create_qr_for_booking(booking_id: str) -> str:
    filename = f"{booking_id}.png"
    filepath = QR_DIR / filename
    qrcode.make(booking_id).save(filepath)
    return f"/qrcodes/{filename}"


@app.get("/")
def home(request: Request, db: Session = Depends(get_db)):
    customers = db.scalars(select(Customer).order_by(Customer.name)).all()
    structures = db.scalars(select(Structure).order_by(Structure.code)).all()
    bookings = db.scalars(select(Booking).order_by(Booking.created_at.desc())).all()
    events = db.scalars(select(Event).order_by(Event.id.desc())).all()
    umbrellas = [s for s in structures if s.type == "umbrella"]
    cabins = [s for s in structures if s.type == "cabin"]
    parking = [s for s in structures if s.type == "parking"]
    return templates.TemplateResponse("index.html", {
        "request": request,
        "app_name": APP_NAME,
        "customers": customers,
        "umbrellas": umbrellas,
        "cabins": cabins,
        "parking": parking,
        "bookings": bookings[:10],
        "events": events,
    })


@app.get("/admin")
def admin(request: Request, db: Session = Depends(get_db)):
    customers = db.scalars(select(Customer).order_by(Customer.name)).all()
    structures = db.scalars(select(Structure).order_by(Structure.code)).all()
    bookings = db.scalars(select(Booking).order_by(Booking.created_at.desc())).all()
    events = db.scalars(select(Event).order_by(Event.id.desc())).all()
    wallet = db.scalars(select(WalletTransaction).order_by(WalletTransaction.id.desc())).all()
    return templates.TemplateResponse("admin.html", {
        "request": request,
        "app_name": APP_NAME,
        "customers": customers,
        "structures": structures,
        "bookings": bookings,
        "events": events,
        "wallet": wallet,
    })


@app.post("/book")
def create_booking(
    customer_name: str = Form(...),
    structure_code: str = Form(...),
    booking_type: str = Form("daily"),
    db: Session = Depends(get_db),
):
    structure = db.scalar(select(Structure).where(Structure.code == structure_code))
    if not structure:
        raise HTTPException(status_code=404, detail="Struttura non trovata")
    if structure.status != "available":
        raise HTTPException(status_code=400, detail="Struttura non disponibile")

    booking_id = str(uuid.uuid4())
    qr_path = create_qr_for_booking(booking_id)
    booking = Booking(
        id=booking_id,
        customer_name=customer_name,
        structure_code=structure_code,
        booking_type=booking_type,
        status="confirmed",
        qr_path=qr_path,
    )
    db.add(booking)
    structure.status = "booked"
    db.commit()
    return RedirectResponse(url="/admin", status_code=303)


@app.post("/wallet/topup")
def wallet_topup(
    customer_name: str = Form(...),
    amount: int = Form(...),
    db: Session = Depends(get_db),
):
    customer = db.scalar(select(Customer).where(Customer.name == customer_name))
    if not customer:
        raise HTTPException(status_code=404, detail="Cliente non trovato")
    customer.wallet_balance += amount
    db.add(WalletTransaction(customer_name=customer_name, amount=amount, type="recharge", description="Ricarica wallet"))
    db.commit()
    return RedirectResponse(url="/admin", status_code=303)


@app.post("/events")
def create_event(
    name: str = Form(...),
    date: str = Form(""),
    price: int = Form(0),
    db: Session = Depends(get_db),
):
    db.add(Event(name=name, date=date, price=price, status="active"))
    db.commit()
    return RedirectResponse(url="/admin", status_code=303)


@app.get("/api/health")
def health():
    return {"status": "ok", "app": APP_NAME}
