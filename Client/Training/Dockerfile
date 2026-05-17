FROM python:3.11-slim

WORKDIR /app

RUN pip install flask redis cloudevents requests

RUN pip install torch --extra-index-url https://download.pytorch.org/whl/cpu

COPY FrameWork /app/FrameWork
RUN pip install /app/FrameWork

COPY Client/Training/training.py .

EXPOSE 8080

CMD ["python", "training.py"]