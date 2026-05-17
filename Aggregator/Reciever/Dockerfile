FROM python:3.11-slim
WORKDIR /app
RUN pip install flask redis requests cloudevents
COPY FrameWork /app/FrameWork
RUN pip install /app/FrameWork
COPY Aggregator/Reciever/receiver.py .
EXPOSE 80
CMD ["python", "receiver.py"]