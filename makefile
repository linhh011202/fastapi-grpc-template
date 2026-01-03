.PHONY: proto
proto:
	mkdir -p ./pb
	uv run python -m grpc_tools.protoc -I./protos -I$$(uv run python -c "import site; print(site.getsitepackages()[0])") --python_out=./pb --grpc_python_out=./pb --pyi_out=./pb ./protos/*.proto
	touch ./pb/__init__.py

run:
	uv run main.py