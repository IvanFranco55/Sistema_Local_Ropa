# Usamos una imagen ligera de Python
FROM python:3.11-slim

# Evita que Python genere archivos basura .pyc
ENV PYTHONDONTWRITEBYTECODE 1
ENV PYTHONUNBUFFERED 1

# Carpeta de trabajo dentro del contenedor
WORKDIR /code

# Instalamos las dependencias
COPY requirements.txt /code/
RUN pip install --upgrade pip
RUN pip install -r requirements.txt

# Copiamos el resto del código
COPY . /code/