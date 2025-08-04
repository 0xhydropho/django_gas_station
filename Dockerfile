FROM python:3.9.13-slim

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1

ENV PYTHONUNBUFFERED=1

RUN pip install --upgrade pip

RUN apt update && apt install binutils libproj-dev gdal-bin libpq-dev gcc build-essential libgeos-dev libgdal-dev -y

COPY requirements.txt .

RUN pip install --no-cache-dir -r requirements.txt

COPY . .

EXPOSE 8000

RUN chmod +x  /app/entrypoint.sh

CMD ["/app/entrypoint.sh"]