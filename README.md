# Chatbots Manager

## Install MySQL

1. Update the package list. Run the following command in your terminal:
   ```sudo apt update```

2. Install MySQL. Run the following command to install the latest version of MySQL:
   ```sudo apt install mysql-server```

3. Access the MySQL UI. There are two ways to access the MySQL UI:
   Using the command line. Run the following command to connect to the MySQL server as the root user:
   ```mysql -u root -p```

Complete MySQL
installation <a href="https://www.digitalocean.com/community/tutorials/how-to-install-mysql-on-ubuntu-20-04">link</a>

### Install MYSQL-Workbench
```commandline
sudo apt update
```

```commandline
sudo snap install mysql-workbench-community
```


## Setup Application
```commandline
python -m venv venv
```
```commandline
source venv/bin/activate
```
```commandline
pip install -r requirements.txt
```
```commandline
python manage.py migrate
```
```commandline
python manage.py create_default_users
```
```commandline
python manage.py create_default_platforms
```
```commandline
python manage.py populate_bot_templates
```
```commandline
python manage.py runserver
```

You can login to `/admin` panel by using the superuser account:

- username: superuser
- password: password

Other users can be used to login to client dashboard:

- username: admin/manager/employee/thy_admin/thy_manager/thy_employee
- password: password

# Docker

#### Build Docker image
```
docker build -t bots-manager-dashboard:development . --no-cache
```

#### Run it

```
docker run -it -p 8015:8015 --env-file .env --network host bots-manager-dashboard:development
```

#### Tag it
```
docker tag bots-manager-dashboard:development <DOCKER-HUB-USERNAME>/bots-manager-dashboard:<TAG>
```

#### Push it
```
docker push <DOCKER-HUB-USERNAME>/bots-manager-dashboard:<TAG>
```

```commandline
gcloud run deploy bots-manager-dashboard \
  --image=<DOCKER-HUB-USERNAME>/bots-manager-dashboard:<TAG> \
  --platform=managed \
  --allow-unauthenticated \
  --region=europe-west3 \
  --memory=1Gi \
  --port=8015 \
  --no-cpu-boost \
  --add-cloudsql-instances=<PROJECT-ID>:europe-west3:assistant-mysql-... \
  --service-account=<SERVICE-ACCOUNT>.iam.gserviceaccount.com \
  --update-secrets=SECRET_NAME=bots-manager-dashboard-env-keys:latest \
  --set-env-vars=PROJECT_ENV=prod,HOST=bots-manager-dashboard-769998156667.europe-west3.run.app \
  --description="a description" 
```

## Run Calls Server

To handle voice interactions for the chatbot, you need to run the calls server. This server manages real-time voice communication using the voice agent.

```commandline
cd apps/agents
python3 voice_agent.py dev
```