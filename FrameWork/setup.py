from setuptools import setup, find_packages

setup(
    name="sfl_framework",
    version="0.1.0",
    packages=find_packages(),
    install_requires=[
        "flask>=2.0.0",
        "redis>=4.0.0",
        "requests>=2.25.0",
        "cloudevents>=1.0.0",
        "numpy>=1.20.0",
    ],
    extras_require={
        "test": [
            "pytest>=6.0.0",
            "pytest-cov>=2.10.0",
            "pytest-mock>=3.0.0",
        ],
    },
)
