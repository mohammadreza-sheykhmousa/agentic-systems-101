from fastapi import FastAPI
import fastapi
from pydantic import BaseModel
from sqlmodel import SQLModel, Field, create_engine, Session, select
from contextlib import asynccontextmanager
from fastapi import Depends
from pwdlib import PasswordHash
import jwt
from datetime import date, datetime, timedelta, timezone
from fastapi.security import OAuth2PasswordRequestForm
from fastapi.security import OAuth2PasswordBearer
import logging
from pydantic_settings import BaseSettings, SettingsConfigDict

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger("task_habit_api")

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="token")


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env")

    secret_key: str
    algorithm: str = "HS256"

settings = Settings()

SECRET_KEY = settings.secret_key
ALGORITHM = settings.algorithm



class TaskBase(SQLModel):
    title: str
    done: bool = False
    due_date: date | None = None

class TaskCreate(TaskBase):
    pass

class Task(TaskBase, table=True):
    id: int | None = Field(default=None, primary_key=True)
    owner_id: int = Field(foreign_key="user.id")


engine = create_engine("sqlite:///database.db")

def get_session():
    with Session(engine) as session:
        yield session


@asynccontextmanager
async def lifespan(app: FastAPI):
    SQLModel.metadata.create_all(engine)
    yield

class UserBase(SQLModel):
    username: str = Field(unique=True)

class UserCreate(UserBase):
    password: str

class User(UserBase, table=True):
    id: int | None = Field(default=None, primary_key=True)
    hashed_password: str



password_hash = PasswordHash.recommended()

def hash_password(password: str) -> str:
    return password_hash.hash(password)

def verify_password(password: str, hashed: str) -> bool:
    return password_hash.verify(password, hashed)


def get_current_user(token: str = Depends(oauth2_scheme), session: Session = Depends(get_session)) -> User:
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        username = payload.get("sub")
    except jwt.PyJWTError:
        raise fastapi.HTTPException(status_code=401, detail="Invalid or expired token")

    user = session.exec(select(User).where(User.username == username)).first()
    if not user:
        raise fastapi.HTTPException(status_code=401, detail="Invalid or expired token")
    return user

app = FastAPI(lifespan=lifespan)

from fastapi.middleware.cors import CORSMiddleware

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.get("/")
def read_root(session: Session = Depends(get_session)):
    return {"message": "Welcome to your Task & Habit Tracker API!"}

@app.get("/tasks")
def list_tasks(skip: int = 0, limit: int = 10, session: Session = Depends(get_session), current_user: User = Depends(get_current_user)):
    return session.exec(
        select(Task).where(Task.owner_id == current_user.id).offset(skip).limit(limit)
    ).all()

@app.post("/tasks")
def create_task(task: TaskCreate, session: Session = Depends(get_session), current_user: User = Depends(get_current_user)):
    new_task = Task.model_validate(task, update={"owner_id": current_user.id})
    session.add(new_task)
    session.commit()
    session.refresh(new_task)
    return new_task

@app.get("/tasks/{task_id}")
def get_task(task_id: int, session: Session = Depends(get_session), current_user: User = Depends(get_current_user)):
    task = session.get(Task, task_id)
    if not task or task.owner_id != current_user.id:
        raise fastapi.HTTPException(status_code=404, detail="Task not found")
    return task


@app.put("/tasks/{task_id}")
def update_task(task_id: int, task: TaskCreate, session: Session = Depends(get_session), current_user: User = Depends(get_current_user)):
    existing_task = session.get(Task, task_id)
    if not existing_task or existing_task.owner_id != current_user.id:
        raise fastapi.HTTPException(status_code=404, detail="Task not found")
    existing_task.title = task.title
    existing_task.done = task.done
    existing_task.due_date = task.due_date
    session.add(existing_task)
    session.commit()
    session.refresh(existing_task)
    return existing_task

@app.delete("/tasks/{task_id}")
def delete_task(task_id: int, session: Session = Depends(get_session), current_user: User = Depends(get_current_user)):
    task = session.get(Task, task_id)
    if not task or task.owner_id != current_user.id:
        raise fastapi.HTTPException(status_code=404, detail="Task not found")
    session.delete(task)
    session.commit()
    return {"message": "Task deleted successfully"}

class HabitBase(SQLModel):
    name: str
    target_per_week: int = 7   # e.g. 7 = daily, 3 = three times a week

class HabitCreate(HabitBase):
    pass

class Habit(HabitBase, table=True):
    id: int | None = Field(default=None, primary_key=True)
    owner_id: int = Field(foreign_key="user.id")


@app.get("/habits")
def list_habits(skip: int = 0, limit: int = 10, session: Session = Depends(get_session), current_user: User = Depends(get_current_user)):
    return session.exec(
        select(Habit).where(Habit.owner_id == current_user.id).offset(skip).limit(limit)
    ).all()

@app.post("/habits")
def create_habit(habit: HabitCreate, session: Session = Depends(get_session), current_user: User = Depends(get_current_user)):
    new_habit = Habit.model_validate(habit, update={"owner_id": current_user.id})
    session.add(new_habit)
    session.commit()
    session.refresh(new_habit)
    return new_habit

@app.get("/habits/{habit_id}")
def get_habit(habit_id: int, session: Session = Depends(get_session), current_user: User = Depends(get_current_user)):
    habit = session.get(Habit, habit_id)
    if not habit or habit.owner_id != current_user.id:
        raise fastapi.HTTPException(status_code=404, detail="Habit not found")
    return habit

@app.put("/habits/{habit_id}")
def update_habit(habit_id: int, habit: HabitCreate, session: Session = Depends(get_session), current_user: User = Depends(get_current_user)):
    existing_habit = session.get(Habit, habit_id)
    if not existing_habit or existing_habit.owner_id != current_user.id:
        raise fastapi.HTTPException(status_code=404, detail="Habit not found")
    existing_habit.name = habit.name
    existing_habit.target_per_week = habit.target_per_week
    session.add(existing_habit)
    session.commit()
    session.refresh(existing_habit)
    return existing_habit

@app.delete("/habits/{habit_id}")
def delete_habit(habit_id: int, session: Session = Depends(get_session), current_user: User = Depends(get_current_user)):
    habit = session.get(Habit, habit_id)
    if not habit or habit.owner_id != current_user.id:
        raise fastapi.HTTPException(status_code=404, detail="Habit not found")
    session.delete(habit)
    session.commit()
    return {"message": "Habit deleted successfully"}

class HabitEntryBase(SQLModel):
    completed_on: date

class HabitEntryCreate(HabitEntryBase):
    pass

class HabitEntry(HabitEntryBase, table=True):
    id: int | None = Field(default=None, primary_key=True)
    habit_id: int = Field(foreign_key="habit.id")

@app.get("/habits/{habit_id}/entries")
def list_habit_entries(habit_id: int, session: Session = Depends(get_session), current_user: User = Depends(get_current_user)):
    habit = session.get(Habit, habit_id)
    if not habit or habit.owner_id != current_user.id:
        raise fastapi.HTTPException(status_code=404, detail="Habit not found")
    entries = session.exec(select(HabitEntry).where(HabitEntry.habit_id == habit_id)).all()
    return entries


@app.post("/habits/{habit_id}/entries")
def create_habit_entry(habit_id: int, entry: HabitEntryCreate, session: Session = Depends(get_session), current_user: User = Depends(get_current_user)):
    habit = session.get(Habit, habit_id)
    if not habit or habit.owner_id != current_user.id:
        raise fastapi.HTTPException(status_code=404, detail="Habit not found")
    new_entry = HabitEntry(completed_on=entry.completed_on, habit_id=habit_id)
    session.add(new_entry)
    session.commit()
    session.refresh(new_entry)
    return new_entry


@app.post("/register", response_model=UserBase)
def register(user: UserCreate, session: Session = Depends(get_session)):
    existing = session.exec(select(User).where(User.username == user.username)).first()
    if existing:
        raise fastapi.HTTPException(status_code=400, detail="Username already taken")
    new_user = User(username=user.username, hashed_password=hash_password(user.password))
    session.add(new_user)
    session.commit()
    session.refresh(new_user)
    logger.info(f"New user registered: {new_user.username}")
    return new_user


def create_access_token(username: str) -> str:
    expire = datetime.now(timezone.utc) + timedelta(minutes=30)
    payload = {"sub": username, "exp": expire}
    return jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)

@app.post("/token")
def login(form_data: OAuth2PasswordRequestForm = Depends(), session: Session = Depends(get_session)):
    user = session.exec(select(User).where(User.username == form_data.username)).first()
    if not user or not verify_password(form_data.password, user.hashed_password):
        logger.warning(f"Failed login attempt for username={form_data.username}")
        raise fastapi.HTTPException(status_code=401, detail="Incorrect username or password")
    logger.info(f"User logged in: {user.username}")
    token = create_access_token(user.username)
    return {"access_token": token, "token_type": "bearer"}
