cd /opt  
cp ldap_admin_flask/config.py /opt
mv ldap_admin_flask ldap_admin_flask.backup$$
git clone https://github.com/ChrisMcGowanAu/ldap_admin_flask.git
cd ldap_admin_flask
cp /opt/config.py .
python3 -m venv venv
venv/bin/pip install --upgrade pip
venv/bin/pip install -r requirements.txt
venv/bin/pip install black isort ruff flake8 pytest
venv/bin/pip install -r requirements.locked.txt
tools/smoke_imports.sh 
tools/qa.sh 
venv/bin/gunicorn --bind 0.0.0.0:5000 app:app
