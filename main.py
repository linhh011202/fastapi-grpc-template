import asyncio
import grpc
import sys
from pathlib import Path
from fastapi import FastAPI, Request, Response
from google.protobuf.json_format import MessageToDict, ParseDict
from google.protobuf import descriptor_pb2
from google.api import annotations_pb2, http_pb2
from grpc_reflection.v1alpha import reflection
import uvicorn

# Add pb directory to Python path
sys.path.insert(0, str(Path(__file__).parent / "pb"))

import bar_pb2
import bar_pb2_grpc


# Shared Business Logic
class BarService:
    """Shared service implementation for both gRPC and HTTP"""
    
    def get_order(self, order: str) -> str:
        """Business logic for GetOrder"""
        return f"Order '{order}' is being processed"


# Singleton instance
bar_service = BarService()


# gRPC Service Implementation - wraps shared service
class BarServicer(bar_pb2_grpc.BarServicer):
    def GetOrder(self, request, context):
        order_status = bar_service.get_order(request.order)
        return bar_pb2.OrderResponse(order_status=order_status)


# FastAPI HTTP Service - Auto-register from proto annotations
app = FastAPI()


def register_grpc_gateway_routes(app: FastAPI, service_descriptor, servicer_instance):
    """Auto-register HTTP routes from google.api.http annotations in proto"""
    
    for method in service_descriptor.methods:
        # Get HTTP options from proto
        http_options = method.GetOptions().Extensions[annotations_pb2.http]
        
        if http_options.HasField('post'):
            path = http_options.post
            http_method = "POST"
        elif http_options.HasField('get'):
            path = http_options.get
            http_method = "GET"
        elif http_options.HasField('put'):
            path = http_options.put
            http_method = "PUT"
        elif http_options.HasField('delete'):
            path = http_options.delete
            http_method = "DELETE"
        elif http_options.HasField('patch'):
            path = http_options.patch
            http_method = "PATCH"
        else:
            continue  # No HTTP mapping
        
        # Get request/response types
        request_type = method.input_type._concrete_class
        response_type = method.output_type._concrete_class
        
        # Create handler function
        def create_handler(method_name, req_type, resp_type):
            async def handler(request: Request):
                body = await request.json()
                # Convert to protobuf
                pb_request = ParseDict(body, req_type())
                # Call gRPC method
                grpc_method = getattr(servicer_instance, method_name)
                pb_response = grpc_method(pb_request, None)
                # Convert to dict
                return MessageToDict(pb_response, preserving_proto_field_name=True)
            return handler
        
        # Register route
        handler = create_handler(method.name, request_type, response_type)
        
        if http_method == "POST":
            app.post(path)(handler)
        elif http_method == "GET":
            app.get(path)(handler)
        elif http_method == "PUT":
            app.put(path)(handler)
        elif http_method == "DELETE":
            app.delete(path)(handler)
        elif http_method == "PATCH":
            app.patch(path)(handler)
        
        print(f"✓ Auto-registered: {http_method} {path} -> {method.name}")


# Auto-register all routes from proto annotations
servicer = BarServicer()
service_descriptor = bar_pb2.DESCRIPTOR.services_by_name['Bar']
register_grpc_gateway_routes(app, service_descriptor, servicer)


@app.get("/")
def read_root():
    return {
        "message": "Bar Service - Unified gRPC + HTTP", 
        "http_port": 10001,
        "grpc_port": 50051,
        "protocols": ["gRPC", "HTTP REST"],
        "note": "Use gRPC client on port 50051 or HTTP POST /order on port 10001"
    }


async def serve_grpc():
    server = grpc.aio.server()
    bar_pb2_grpc.add_BarServicer_to_server(BarServicer(), server)
    
    # Enable reflection
    SERVICE_NAMES = (
        bar_pb2.DESCRIPTOR.services_by_name['Bar'].full_name,
        reflection.SERVICE_NAME,
    )
    reflection.enable_server_reflection(SERVICE_NAMES, server)
    
    listen_addr = '[::]:50051'
    server.add_insecure_port(listen_addr)
    print(f"Starting gRPC server on {listen_addr}...")
    await server.start()
    await server.wait_for_termination()


async def main():
    """Run both gRPC and HTTP servers"""
    
    # Start gRPC server
    grpc_task = asyncio.create_task(serve_grpc())
    
    # Start HTTP server
    print("Starting HTTP REST server on port 10001...")
    print("Endpoints mapped from proto: POST /order")
    config = uvicorn.Config(app, host="0.0.0.0", port=10001, log_level="info")
    server = uvicorn.Server(config)
    http_task = asyncio.create_task(server.serve())
    
    await asyncio.gather(grpc_task, http_task)


if __name__ == "__main__":
    asyncio.run(main())