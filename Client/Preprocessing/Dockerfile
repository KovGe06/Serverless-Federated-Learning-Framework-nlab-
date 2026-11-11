FROM python:3.11-slim

WORKDIR /app

RUN pip install flask requests redis cloudevents

COPY FrameWork /app/FrameWork
RUN pip install /app/FrameWork
COPY DATA/mot_train /app/data/mot_train
COPY Client/Preprocessing/preprocessor.py .

EXPOSE 8080

CMD ["python", "preprocessor.py"]