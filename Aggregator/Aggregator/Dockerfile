FROM python:3.11-slim
WORKDIR /app
RUN pip install flask redis requests cloudevents
COPY FrameWork /app/FrameWork
RUN pip install /app/FrameWork
COPY Aggregator/Aggregator/aggregator.py .
EXPOSE 80
CMD ["python", "aggregator.py"]