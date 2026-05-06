from sqlalchemy import create_engine, Column, Integer, String, Float, DateTime, Text
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker
from datetime import datetime
 
DATABASE_URL = "sqlite:///./catalyst_platform.db"

engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False})
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


#feedback loop

class CatalystRecord(Base):
    __tablename__ = "catalysts"

    id = Column(Integer, primary_key=True, index=True)
    material_id = Column(String, unique=True, index=True)
    formula = Column(String)
    source = Column(String)
    reaction = Column(String)
    predicted_activity = Column(Float, nullable=True)
    predicted_stability = Column(Float, nullable=True)
    predicted_selectivity = Column(Float, nullable=True)
    composition_details = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    
    
    
    
class FeedbackRecord(Base):
    __tablename__ = "feedback"

    id = Column(Integer, primary_key=True, index=True)
    catalyst_id = Column(String)
    researcher_name = Column(String)
    measured_yield = Column(Float)
    measured_selectivity = Column(Float)
    measured_activity = Column(Float, nullable=True)
    notes = Column(Text, nullable=True)
    logged_at = Column(DateTime, default=datetime.utcnow)
    
    
    
class ModelVersion(Base):
    __tablename__ = "model_versions"

    id = Column(Integer, primary_key=True, index=True)
    version = Column(Integer)
    trained_at = Column(DateTime, default=datetime.utcnow)
    data_points_used = Column(Integer)
    trigger_reason = Column(String)
    
def init_db():
    Base.metadata.create_all(bind=engine)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()