from django.shortcuts import get_object_or_404
from django.db.models import *
from django.db import transaction
from sistema_escolar_backend.serializers import UserSerializer
from sistema_escolar_backend.serializers import *
from sistema_escolar_backend.models import *
from rest_framework import permissions
from rest_framework import generics
from rest_framework import status
from rest_framework.response import Response
from django.contrib.auth.models import Group, User
from django.utils.dateparse import parse_date

# Campos que el frontend debe enviar para registrar un alumno
CAMPOS_REQUERIDOS = ["first_name", "last_name", "email", "password", "matricula",
                     "fecha_nacimiento", "curp", "rfc", "telefono", "ocupacion"]


class AlumnosView(generics.CreateAPIView):
    # Permisos por método (igual que en AdminView): POST no requiere autenticación
    def get_permissions(self):
        if self.request.method in ['GET', 'PUT', 'DELETE']:
            return [permissions.IsAuthenticated()]
        return []

        # Obtener un alumno por id (GET /alumnos/?id=1)
    def get(self, request, *args, **kwargs):
        alumno = get_object_or_404(Alumnos, id=request.GET.get("id"))
        alumno = AlumnoSerializer(alumno, many=False).data
        return Response(alumno, 200)

    # Registrar nuevo alumno
    @transaction.atomic
    def post(self, request, *args, **kwargs):

        # Serializamos los datos de autenticación para validarlos
        user = UserSerializer(data=request.data)
        if not user.is_valid():
            return Response(user.errors, status=status.HTTP_400_BAD_REQUEST)

        # Validar que lleguen todos los campos obligatorios
        faltantes = [c for c in CAMPOS_REQUERIDOS if not request.data.get(c)]
        if faltantes:
            return Response({"message": "Faltan campos obligatorios", "campos": faltantes},
                            status=status.HTTP_400_BAD_REQUEST)

        fecha_nacimiento = parse_date(str(request.data["fecha_nacimiento"])[:10])
        if fecha_nacimiento is None:
            return Response({"message": "fecha_nacimiento debe tener formato YYYY-MM-DD"},
                            status=status.HTTP_400_BAD_REQUEST)

        try:
            edad = int(request.data.get("edad")) if request.data.get("edad") not in (None, "") else None
        except (TypeError, ValueError):
            return Response({"message": "edad debe ser un número"}, status=status.HTTP_400_BAD_REQUEST)

        role = request.data.get("rol") or "alumno"
        email = request.data["email"]

        # Valida si existe el usuario o bien el email registrado
        if User.objects.filter(email=email).exists():
            return Response({"message": "Usuario " + email + ", ya está registrado"},
                            status=status.HTTP_400_BAD_REQUEST)

        # Grabar datos del usuario --- esto va en la tabla auth_user (create_user cifra la contraseña)
        user = User.objects.create_user(username=email,
                                        email=email,
                                        password=request.data["password"],
                                        first_name=request.data["first_name"],
                                        last_name=request.data["last_name"],
                                        is_active=True)

        # Se guarda en la BD el tipo de rol -> Alumno
        group, created = Group.objects.get_or_create(name=role)
        group.user_set.add(user)

        # Almacenar los datos adicionales del alumno
        alumno = Alumnos.objects.create(user=user,
                                        matricula=request.data["matricula"],
                                        fecha_nacimiento=fecha_nacimiento,
                                        edad=edad,
                                        curp=request.data["curp"].upper(),
                                        rfc=request.data["rfc"].upper(),
                                        telefono=request.data["telefono"],
                                        ocupacion=request.data["ocupacion"])

        return Response({"message": "Alumno creado correctamente", "id": alumno.id},
                        status=status.HTTP_201_CREATED)



        # Actualizar los datos de un alumno (PUT /alumnos/)
    @transaction.atomic
    def put(self, request, *args, **kwargs):
        alumno = get_object_or_404(Alumnos, id=request.data.get("id"))

        # Datos adicionales del alumno
        alumno.matricula = request.data.get("matricula", alumno.matricula)
        if request.data.get("fecha_nacimiento"):
            fecha_nacimiento = parse_date(str(request.data["fecha_nacimiento"])[:10])
            if fecha_nacimiento is None:
                return Response({"message": "fecha_nacimiento debe tener formato YYYY-MM-DD"},
                                status=status.HTTP_400_BAD_REQUEST)
            alumno.fecha_nacimiento = fecha_nacimiento
        if request.data.get("edad") not in (None, ""):
            try:
                alumno.edad = int(request.data.get("edad"))
            except (TypeError, ValueError):
                return Response({"message": "edad debe ser un número"},
                                status=status.HTTP_400_BAD_REQUEST)
        alumno.curp = request.data.get("curp", alumno.curp).upper()
        alumno.rfc = request.data.get("rfc", alumno.rfc).upper()
        alumno.telefono = request.data.get("telefono", alumno.telefono)
        alumno.ocupacion = request.data.get("ocupacion", alumno.ocupacion)
        alumno.save()

        # Datos del usuario --- esto va en la tabla auth_user
        user = alumno.user
        user.first_name = request.data.get("first_name", user.first_name)
        user.last_name = request.data.get("last_name", user.last_name)
        user.save()

        return Response({"message": "Alumno actualizado correctamente",
                         "alumno": AlumnoSerializer(alumno).data}, 200)

    # Eliminar un alumno (DELETE /alumnos/?id=1)
    @transaction.atomic
    def delete(self, request, *args, **kwargs):
        alumno = get_object_or_404(Alumnos, id=request.GET.get("id"))
        try:
            # Al borrar el usuario también se borra el alumno (CASCADE)
            alumno.user.delete()
            return Response({"details": "Alumno eliminado correctamente"}, 200)
        except Exception:
            return Response({"details": "Algo pasó al eliminar el alumno"}, 400)


class AlumnosAll(generics.CreateAPIView):
    # Lista de alumnos (GET /lista-alumnos/) - requiere token
    permission_classes = (permissions.IsAuthenticated,)
    def get(self, request, *args, **kwargs):
        alumnos = Alumnos.objects.filter(user__is_active=1).order_by("id")
        lista = AlumnoSerializer(alumnos, many=True).data
        return Response(lista, 200)