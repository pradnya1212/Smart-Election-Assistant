from flask_sqlalchemy import SQLAlchemy
from datetime import datetime

db = SQLAlchemy()

class Voter(db.Model):
    __tablename__ = 'voters'
    
    id = db.Column(db.Integer, primary_key=True)
    voter_id = db.Column(db.String(50), unique=True, nullable=False)
    name = db.Column(db.String(100), nullable=False)
    age = db.Column(db.Integer, nullable=False)
    address = db.Column(db.Text, nullable=False)
    has_voted = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    def to_dict(self):
        return {
            "id": self.id,
            "voter_id": self.voter_id,
            "name": self.name,
            "age": self.age,
            "address": self.address,
            "has_voted": self.has_voted,
            "created_at": self.created_at.strftime("%Y-%m-%d %H:%M:%S") if self.created_at else None
        }

class Category(db.Model):
    __tablename__ = 'categories'
    
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), unique=True, nullable=False)

    def to_dict(self):
        return {
            "id": self.id,
            "name": self.name
        }

class Candidate(db.Model):
    __tablename__ = 'candidates'
    
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    party = db.Column(db.String(100), nullable=False)
    category = db.Column(db.String(100), default="Mayor")
    votes_count = db.Column(db.Integer, default=0)

    def to_dict(self):
        return {
            "id": self.id,
            "name": self.name,
            "party": self.party,
            "category": self.category,
            "votes_count": self.votes_count
        }

class CandidateProfile(db.Model):
    """Public information about a candidate. None means that a value is not known."""
    __tablename__ = 'candidate_profiles'

    id = db.Column(db.Integer, primary_key=True)
    candidate_id = db.Column(db.Integer, db.ForeignKey('candidates.id'), unique=True, nullable=False)
    constituency = db.Column(db.String(120), nullable=False)
    age = db.Column(db.Integer)
    education = db.Column(db.String(200))
    profession = db.Column(db.String(200))
    previous_offices = db.Column(db.JSON(none_as_null=True))
    assets = db.Column(db.BigInteger)
    liabilities = db.Column(db.BigInteger)
    criminal_cases = db.Column(db.Integer)
    manifesto = db.Column(db.JSON(none_as_null=True))
    contact = db.Column(db.String(200))
    source_url = db.Column(db.String(500))
    verified_on = db.Column(db.Date)
    is_sample = db.Column(db.Boolean, default=False, nullable=False)

    candidate = db.relationship('Candidate')

    def to_dict(self):
        return {
            "id": self.candidate_id,
            "name": self.candidate.name,
            "party": self.candidate.party,
            "category": self.candidate.category,
            "constituency": self.constituency,
            "age": self.age,
            "education": self.education,
            "profession": self.profession,
            "previous_offices": self.previous_offices,
            "assets": self.assets,
            "liabilities": self.liabilities,
            "criminal_cases": self.criminal_cases,
            "manifesto": self.manifesto,
            "contact": self.contact,
            "source_url": self.source_url,
            "verified_on": self.verified_on.isoformat() if self.verified_on else None,
            "is_sample": self.is_sample
        }

class Vote(db.Model):
    __tablename__ = 'votes'
    
    id = db.Column(db.Integer, primary_key=True)
    voter_id = db.Column(db.String(50), nullable=False)
    candidate_id = db.Column(db.Integer, db.ForeignKey('candidates.id'), nullable=False)
    voted_at = db.Column(db.DateTime, default=datetime.utcnow)

    def to_dict(self):
        return {
            "id": self.id,
            "voter_id": self.voter_id,
            "candidate_id": self.candidate_id,
            "voted_at": self.voted_at.strftime("%Y-%m-%d %H:%M:%S") if self.voted_at else None
        }

class Feedback(db.Model):
    __tablename__ = "feedback"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    rating = db.Column(db.Integer, nullable=False)
    comment = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    def to_dict(self):
        return {
            "id": self.id,
            "name": self.name,
            "rating": self.rating,
            "comment": self.comment,
            "created_at": self.created_at.strftime("%Y-%m-%d %H:%M:%S")
            if self.created_at else None
        } 
