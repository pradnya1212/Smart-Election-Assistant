import pytest
from app import app, generate_voter_id
from candidate_profiles import format_rupees, import_profiles, validate_entry
from models import db, Candidate, CandidateProfile, Category
import json

@pytest.fixture
def client():
    app.config['TESTING'] = True
    app.config['WTF_CSRF_ENABLED'] = False
    with app.test_client() as client:
        yield client

def test_home_page(client):
    """Test if home page loads successfully"""
    rv = client.get('/')
    assert rv.status_code == 200
    assert b'VoteGuide AI' in rv.data

def test_guide_route(client):
    """Test if the guide returns all steps"""
    rv = client.get('/guide')
    assert rv.status_code == 200
    json_data = rv.get_json()
    assert 'steps' in json_data
    assert len(json_data['steps']) > 0

def test_ask_empty(client):
    """Test edge case: Empty query to AI"""
    rv = client.get('/ask')
    assert rv.status_code == 200
    assert rv.get_json()['message'] == 'Please ask a question.'

def test_ask_query(client):
    """Test normal query to AI"""
    rv = client.get('/ask?q=how')
    assert rv.status_code == 200
    assert 'message' in rv.get_json()

def test_check_eligibility_valid(client):
    """Test valid age eligibility"""
    rv = client.get('/check?age=20')
    assert rv.status_code == 200
    json_data = rv.get_json()
    assert json_data['eligible'] is True
    assert 'eligible' in json_data['result']

def test_check_eligibility_invalid_age(client):
    """Test invalid age eligibility"""
    rv = client.get('/check?age=16')
    assert rv.status_code == 200
    json_data = rv.get_json()
    assert json_data['eligible'] is False
    assert '18 or older' in json_data['result']

def test_check_eligibility_missing_age(client):
    """Test edge case: Missing age parameter"""
    rv = client.get('/check')
    assert rv.status_code == 200
    assert rv.get_json()['eligible'] is False

def test_generate_voter_id_success(client):
    """Test full integration flow: successful voter ID generation"""
    rv = client.post('/generate', json={
        "name": "Test User",
        "age": "25",
        "address": "123 Tech Park"
    })
    assert rv.status_code == 200
    json_data = rv.get_json()
    assert json_data['success'] is True
    assert 'Test User' in json_data['message']

def test_generate_voter_id_missing_fields(client):
    """Test edge cases: missing fields in registration"""
    rv = client.post('/generate', json={
        "name": "",
        "age": "16",
        "address": ""
    })
    assert rv.status_code == 200
    json_data = rv.get_json()
    assert json_data['success'] is False
    assert 'Name is missing' in json_data['message']
    assert 'Address is missing' in json_data['message']
    assert 'Age must be 18+' in json_data['message']

def test_generate_voter_id_invalid_age_format(client):
    """Test edge case: invalid age format"""
    rv = client.post('/generate', json={
        "name": "Test",
        "age": "abc",
        "address": "Test Addr"
    })
    assert rv.status_code == 200
    assert rv.get_json()['success'] is False
    assert 'Valid age is required' in rv.get_json()['message']

def test_multilang_guide(client):
    """Test localized guide steps for Hindi and Marathi"""
    rv_hi = client.get('/guide?lang=Hindi')
    assert rv_hi.status_code == 200
    assert 'पात्रता जांचें' in rv_hi.get_json()['steps'][0]

    rv_mr = client.get('/guide?lang=Marathi')
    assert rv_mr.status_code == 200
    assert 'पात्रता तपासा' in rv_mr.get_json()['steps'][0]

def test_multilang_check(client):
    """Test localized eligibility response"""
    rv = client.get('/check?age=20&lang=Hindi')
    assert rv.status_code == 200
    assert 'पात्र' in rv.get_json()['result']

def test_multilang_generate(client):
    """Test localized voter ID advice tag"""
    rv = client.post('/generate', json={
        "name": "राहुल",
        "age": "22",
        "address": "मुंबई",
        "lang": "Hindi"
    })
    assert rv.status_code == 200
    assert rv.get_json()['success'] is True
    assert 'AI Personalized Tip (Hindi)' in rv.get_json()['message']

def test_database_candidates_and_voting_flow(client):
    """Test full database voting flow: registration -> get candidates -> cast vote -> double voting check -> results"""
    # 1. Register Voter
    rv_gen = client.post('/generate', json={
        "name": "Database Test Voter",
        "age": "30",
        "address": "456 DB Street"
    })
    assert rv_gen.status_code == 200
    voter_id = rv_gen.get_json().get('voter_id')
    assert voter_id is not None

    # 2. Get Candidates
    rv_cand = client.get('/candidates')
    assert rv_cand.status_code == 200
    candidates = rv_cand.get_json().get('candidates')
    assert len(candidates) > 0
    candidate_id = candidates[0]['id']

    # 3. Cast Vote
    rv_vote = client.post('/vote', json={
        "voter_id": voter_id,
        "candidate_id": candidate_id
    })
    assert rv_vote.status_code == 200
    assert rv_vote.get_json()['success'] is True
    assert 'Successfully Cast' in rv_vote.get_json()['message']

    # 4. Double Voting Prevention
    rv_vote_twice = client.post('/vote', json={
        "voter_id": voter_id,
        "candidate_id": candidate_id
    })
    assert rv_vote_twice.status_code == 200
    assert rv_vote_twice.get_json()['success'] is False
    assert 'already cast a vote' in rv_vote_twice.get_json()['message']

    # 5. Live Results
    rv_res = client.get('/results')
    assert rv_res.status_code == 200
    assert rv_res.get_json()['total_votes'] > 0

    # 6. Registered Voters List
    rv_voters = client.get('/voters')
    assert rv_voters.status_code == 200
    assert len(rv_voters.get_json()['voters']) > 0

def make_profile(**changes):
    """Build a valid import entry for a made-up candidate"""
    entry = {
        "name": "Test Candidate", "party": "Test Party", "category": "Test Post",
        "constituency": "Test Ward", "source_url": "https://example.org/affidavit",
        "verified_on": "2026-01-31"
    }
    entry.update(changes)
    return {key: value for key, value in entry.items() if value != "REMOVE"}

@pytest.fixture
def profiles(client):
    """Give access to the database and remove the test candidates afterwards"""
    with app.app_context():
        yield
        db.session.rollback()
        ids = [c.id for c in Candidate.query.filter_by(category="Test Post")]
        CandidateProfile.query.filter(CandidateProfile.candidate_id.in_(ids)).delete()
        Candidate.query.filter_by(category="Test Post").delete()
        Category.query.filter_by(name="Test Post").delete()
        db.session.commit()

def get_test_profiles(client):
    """Return the profiles of the test candidates from the API"""
    candidates = client.get('/api/candidate-profiles').get_json()['candidates']
    return [c for c in candidates if c['category'] == 'Test Post']

def test_compare_page(client):
    """Test if the comparison page loads and the sidebar links to it"""
    rv = client.get('/compare')
    assert rv.status_code == 200
    assert b'Know Your Candidates' in rv.data
    assert b'href="/compare"' in client.get('/').data

def test_profile_import_and_api(client, profiles):
    """Test import, alphabetical order, and that vote counts stay out of the comparison"""
    assert import_profiles([
        make_profile(name="Zoya Test", age=40, assets=12500000, previous_offices=[]),
        make_profile(name="amar Test", criminal_cases=0)
    ]) == 2
    first, second = get_test_profiles(client)
    assert [first['name'], second['name']] == ['amar Test', 'Zoya Test']
    assert 'votes_count' not in first
    assert first['criminal_cases'] == 0
    assert first['age'] is None and first['previous_offices'] is None
    assert second['previous_offices'] == []
    assert second['verified_on'] == '2026-01-31'

def test_profile_summary_is_built_from_facts_only(client, profiles):
    """Test that the summary names known values and lists the missing ones"""
    import_profiles([make_profile(age=40, assets=12500000, previous_offices=[], criminal_cases=0)])
    assert get_test_profiles(client)[0]['summary'] == (
        "Test Candidate (Test Party) is a candidate for Test Post in Test Ward. Age: 40. "
        "Previous public offices: none declared. Declared assets: Rs 1,25,00,000. "
        "Declared criminal cases: 0. "
        "Not available: education, profession, declared liabilities."
    )

def test_profile_import_updates_and_clears(client, profiles):
    """Test that a second import replaces the profile and does not keep old values"""
    import_profiles([make_profile(age=40, criminal_cases=2)])
    import_profiles([make_profile(age=41)])
    saved = get_test_profiles(client)
    assert len(saved) == 1
    assert saved[0]['age'] == 41
    assert saved[0]['criminal_cases'] is None

def test_profile_import_saves_all_or_nothing(client, profiles):
    """Test that one bad entry stops the whole import"""
    with pytest.raises(ValueError, match="Candidate 2: source_url"):
        import_profiles([make_profile(), make_profile(name="Other", source_url="REMOVE")])
    with pytest.raises(ValueError, match="twice"):
        import_profiles([make_profile(), make_profile()])
    with pytest.raises(ValueError, match="list"):
        import_profiles({"name": "x"})
    assert get_test_profiles(client) == []

@pytest.mark.parametrize("changes, message", [
    ({"name": " "}, "name is required"),
    ({"constituency": "REMOVE"}, "constituency is required"),
    ({"source_url": "javascript:alert(1)"}, "source_url"),
    ({"source_url": "https://"}, "source_url"),
    ({"verified_on": "REMOVE"}, "verified_on"),
    ({"verified_on": "31-01-2026"}, "verified_on"),
    ({"verified_on": "2999-01-01"}, "future"),
    ({"age": "40"}, "age must be a whole number"),
    ({"criminal_cases": -1}, "criminal_cases"),
    ({"criminal_cases": True}, "criminal_cases"),
    ({"manifesto": "text"}, "manifesto must be a list"),
    ({"manifesto": ["a"] * 6}, "manifesto must be a list"),
    ({"education": "x" * 201}, "education"),
    ({"asets": 5}, "unknown field 'asets'"),
    ({"is_sample": "yes"}, "is_sample"),
])
def test_profile_validation(changes, message):
    """Test that each mistake in an import file is named"""
    assert any(message in error for error in validate_entry(make_profile(**changes)))

def test_profile_sample_needs_no_source():
    """Test that only sample data may leave out the source"""
    entry = make_profile(source_url="REMOVE", verified_on="REMOVE", is_sample=True)
    assert validate_entry(entry) == []
    assert validate_entry(make_profile()) == []

def test_format_rupees():
    """Test Indian digit groups"""
    amounts = [0, 999, 1000, 100000, 12500000, 1234567890]
    assert [format_rupees(a) for a in amounts] == [
        "Rs 0", "Rs 999", "Rs 1,000", "Rs 1,00,000", "Rs 1,25,00,000", "Rs 1,23,45,67,890"]

def test_import_command(client, profiles, tmp_path):
    """Test the command line import with a good and a bad file"""
    runner = app.test_cli_runner()
    path = tmp_path / "candidates.json"
    path.write_text(json.dumps([make_profile()]), encoding="utf-8")
    result = runner.invoke(args=["import-candidates", str(path)])
    assert result.exit_code == 0
    assert "Saved 1 candidate profiles." in result.output
    for text in ("[{}]", "not json"):
        path.write_text(text, encoding="utf-8")
        result = runner.invoke(args=["import-candidates", str(path)])
        assert result.exit_code == 1
        assert "Nothing was saved." in result.output

def test_delete_category_removes_profiles(client, profiles):
    """Test that deleting a category also deletes the profiles of its candidates"""
    category = Category(name="Test Post")
    db.session.add(category)
    db.session.commit()
    import_profiles([make_profile()])
    rv = client.delete(f'/api/categories/{category.id}')
    assert rv.get_json()['success'] is True
    assert get_test_profiles(client) == []
    assert CandidateProfile.query.filter_by(constituency="Test Ward").count() == 0
