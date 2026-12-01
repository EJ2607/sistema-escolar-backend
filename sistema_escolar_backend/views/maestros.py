import json
from datetime import datetime, time, date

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
from django.utils import timezone
from django.utils.dateparse import parse_date

# Campos que el frontend debe enviar para registrar un maestro
CAMPOS_REQUERIDOS = ["first_name", "last_name", "email", "password", "id_trabajador",
                     "fecha_nacimiento", "telefono", "rfc", "cubiculo", "area_investigacion"]


def calcular_edad(nacimiento: date) -> int:
    hoy = date.today()
    return hoy.year - nacimiento.year - ((hoy.month, hoy.day) < (nacimiento.month, nacimiento.day))


class MaestrosView(generics.CreateAPIView):
    # Permisos por método (igual que en AdminView): POST no requiere autenticación
    def get_permissions(self):
        if self.request.method in ['GET', 'PUT', 'DELETE']:
            return [permissions.IsAuthenticated()]
        return []

        # Obtener un maestro por id (GET /maestros/?id=1)
    def get(self, request, *args, **kwargs):
        maestro = get_object_or_404(Maestros, id=request.GET.get("id"))
        maestro = MaestroSerializer(maestro, many=False).data
        # materias_array se guarda como texto JSON; se regresa como lista real
        try:
            maestro["materias_array"] = json.loads(maestro["materias_array"] or "[]")
        except (TypeError, ValueError):
            maestro["materias_array"] = []
        return Response(maestro, 200)

    # Registrar nuevo maestro
    @transaction.atomic
    def post(self, request, *args, **kwargs):

        # Serializamos los datos de autenticación para validarlos
        user = UserSerializer(data=request.data)
        if not user.is_valid():
            return Response(user.errors, status=status.HTTP_400_BAD_REQUEST)

        # Validar que lleguen todos los campos obligatorios
        faltantes = [c for c in CAMPOS_REQUERIDOS if not request.data.get(c)]
        materias = request.data.get("materias_json")
        if not materias:
            faltantes.append("materias_json")
        if faltantes:
            return Response({"message": "Faltan campos obligatorios", "campos": faltantes},
                            status=status.HTTP_400_BAD_REQUEST)

        nacimiento = parse_date(str(request.data["fecha_nacimiento"])[:10])
        if nacimiento is None:
            return Response({"message": "fecha_nacimiento debe tener formato YYYY-MM-DD"},
                            status=status.HTTP_400_BAD_REQUEST)

        role = request.data.get("rol") or "maestro"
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

        # Se guarda en la BD el tipo de rol -> Maestro
        group, created = Group.objects.get_or_create(name=role)
        group.user_set.add(user)

        # Almacenar los datos adicionales del maestro
        # fecha_nacimiento es DateTimeField en el modelo, por eso se convierte a datetime con zona horaria
        maestro = Maestros.objects.create(
            user=user,
            id_trabajador=request.data["id_trabajador"],
            fecha_nacimiento=timezone.make_aware(datetime.combine(nacimiento, time.min)),
            telefono=request.data["telefono"],
            rfc=request.data["rfc"].upper(),
            cubiculo=request.data["cubiculo"],
            edad=calcular_edad(nacimiento),
            area_investigacion=request.data["area_investigacion"],
            # materias_array es TextField: se guarda la lista como texto JSON
            materias_array=json.dumps(materias, ensure_ascii=False))

        return Response({"message": "Maestro creado correctamente", "id": maestro.id},
                        status=status.HTTP_201_CREATED)



        # Actualizar los datos de un maestro (PUT /maestros/)
    @transaction.atomic
    def put(self, request, *args, **kwargs):
        maestro = get_object_or_404(Maestros, id=request.data.get("id"))

        # Datos adicionales del maestro
        maestro.id_trabajador = request.data.get("id_trabajador", maestro.id_trabajador)
        if request.data.get("fecha_nacimiento"):
            nacimiento = parse_date(str(request.data["fecha_nacimiento"])[:10])
            if nacimiento is None:
                return Response({"message": "fecha_nacimiento debe tener formato YYYY-MM-DD"},
                                status=status.HTTP_400_BAD_REQUEST)
            # fecha_nacimiento es DateTimeField en el modelo, por eso se convierte a datetime con zona horaria
            maestro.fecha_nacimiento = timezone.make_aware(datetime.combine(nacimiento, time.min))
            maestro.edad = calcular_edad(nacimiento)
        maestro.telefono = request.data.get("telefono", maestro.telefono)
        maestro.rfc = request.data.get("rfc", maestro.rfc).upper()
        maestro.cubiculo = request.data.get("cubiculo", maestro.cubiculo)
        maestro.area_investigacion = request.data.get("area_investigacion", maestro.area_investigacion)
        if request.data.get("materias_json") is not None:
            # materias_array es TextField: se guarda la lista como texto JSON
            maestro.materias_array = json.dumps(request.data["materias_json"], ensure_ascii=False)
        maestro.save()

        # Datos del usuario --- esto va en la tabla auth_user
        user = maestro.user
        user.first_name = request.data.get("first_name", user.first_name)
        user.last_name = request.data.get("last_name", user.last_name)
        user.save()

        return Response({"message": "Maestro actualizado correctamente", "id": maestro.id}, 200)

    # Eliminar un maestro (DELETE /maestros/?id=1)
    @transaction.atomic
    def delete(self, request, *args, **kwargs):
        maestro = get_object_or_404(Maestros, id=request.GET.get("id"))
        try:
            # Al borrar el usuario también se borra el maestro (CASCADE)
            maestro.user.delete()
            return Response({"details": "Maestro eliminado correctamente"}, 200)
        except Exception:
            return Response({"details": "Algo pasó al eliminar el maestro"}, 400)


class MaestrosAll(generics.CreateAPIView):
    # Lista de maestros (GET /lista-maestros/) - requiere token
    permission_classes = (permissions.IsAuthenticated,)
    def get(self, request, *args, **kwargs):
        maestros = Maestros.objects.filter(user__is_active=1).order_by("id")
        lista = MaestroSerializer(maestros, many=True).data
        # materias_array se guarda como texto JSON; se regresa como lista real
        for maestro in lista:
            try:
                maestro["materias_array"] = json.loads(maestro["materias_array"] or "[]")
            except (TypeError, ValueError):
                maestro["materias_array"] = []
        return Response(lista, 200)