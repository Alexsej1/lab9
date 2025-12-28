import grpc
import product_pb2
import product_pb2_grpc
from db import get_product_by_id


class ProductService(product_pb2_grpc.ProductServiceServicer):
    async def GetProductById(self, request, context):
        product = await get_product_by_id(request.id)
        if product is None:
            context.set_code(grpc.StatusCode.NOT_FOUND)
            context.set_details("Not found")
            return product_pb2.GetProductByIdResponse(product=None)
        return product_pb2.GetProductByIdResponse(
            product=product_pb2.Product(
                id=product.id,
                name=product.name,
                price=product.price,
            )
        )


async def serve_grpc(port: int = 50051):
    server = grpc.aio.server()
    product_pb2_grpc.add_ProductServiceServicer_to_server(ProductService(), server)
    server.add_insecure_port(f"0.0.0.0:{port}")
    await server.start()
    print("✅ gRPC UserService started on port {port}")
    await server.wait_for_termination()
