import grpc
import user_pb2
import user_pb2_grpc
from db import get_user_by_id


class UserService(user_pb2_grpc.UserServiceServicer):
    async def GetUserById(self, request, context):
        user = await get_user_by_id(request.id)
        if user is None:
            context.set_code(grpc.StatusCode.NOT_FOUND)
            context.set_details("Not found")
            return user_pb2.GetUserByIdResponse(user=None)
        return user_pb2.GetUserByIdResponse(
            user=user_pb2.User(id=user.id, email=user.email, password=user.password)
        )


async def serve_grpc(port: int = 50051):
    server = grpc.aio.server()
    user_pb2_grpc.add_UserServiceServicer_to_server(UserService(), server)
    server.add_insecure_port(f"0.0.0.0:{port}")
    await server.start()
    print("✅ gRPC UserService started on port {port}")
    await server.wait_for_termination()
