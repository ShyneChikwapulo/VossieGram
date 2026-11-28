# VossieGram

Welcome to my comprehensive social media platform, crafted with the powerful Django framework – a robust Python Web Framework. my platform offers a  user experience with real-time chatting capabilities, facilitated by Django and Channels utilizing websockets for instant communication.
Within our platform, users have the freedom to engage in a myriad of activities. They can effortlessly follow and unfollow other users, share their thoughts through posts, express appreciation by liking content, and explore diverse profiles. Our intuitive search feature allows users to easily discover others within the community.



## Installation Guide

Follow these steps to set up the project on your local machine:

note: to use the News-API you need to create an account "https://newsapi.org", then get your free api key. Copy `.env.example` to `.env` and set `NEWS_API_KEY` there:
```bash
cp .env.example .env
```
Set `DJANGO_SECRET_KEY` in `.env` too. You can generate one with:
```bash
python3 -c "from django.core.management.utils import get_random_secret_key as k; print(k())"
```
(run this after Step 4, once Django is installed)

Step 1: Navigate to the Project Folder
Open your terminal and change the directory to the project folder:
```bash
cd /path/to/your/project
```

Step 2: Create a Virtual Environment
Create a virtual environment named .venv. This isolates your project's dependencies from the system-wide Python installation:
```bash
python3 -m venv .venv
```

Step 3: Activate the Virtual Environment
Activate the virtual environment to start using it:
```bash
source .venv/bin/activate
```

Step 4: Install Requirements
Install the project dependencies listed in the requirements.txt file:
```bash
pip install -r requirements.txt
```

Step 5: Run the Server
Apply the database migrations, optionally load demo data, then run the development server:
```bash
python3 manage.py migrate
python3 manage.py seed_demo
python3 manage.py runserver
```
`seed_demo` creates four demo users (`ada`, `kofi`, `thandi`, `miguel`, all with the password `vossiegram-demo`) with posts, follows, likes and a conversation. It only runs when `DJANGO_DEBUG=True`.



