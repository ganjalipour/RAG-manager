# Use the official Python image as the base image
FROM python:3.10.0

# Set the working directory in the container
WORKDIR /app

# Install system dependencies including Poppler for PDF processing
RUN apt-get update && apt-get install -y \
    poppler-utils \
    && rm -rf /var/lib/apt/lists/*

# Copy the Pipfile and Pipfile.lock to the container
COPY ./requirements.txt /app/requirements.txt
# RUN pip install --upgrade pip
# Install Pipenv and dependencies
RUN pip install -r requirements.txt
# Copy the rest of the application code to the container
COPY . /app/

# Set environment variables
ENV LC_ALL=C.UTF-8
ENV LANG=C.UTF-8

RUN python manage.py collectstatic --noinput

EXPOSE 8015

CMD ["gunicorn", "config.wsgi:application", "--bind", "0.0.0.0:8015", "--timeout", "300", "--workers", "2", "--threads", "4", "--worker-class", "gthread", "--preload", "--log-level=debug", "--capture-output", "--enable-stdio-inheritance"]
