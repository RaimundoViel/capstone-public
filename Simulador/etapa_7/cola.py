"""Cola de pacientes independiente de la agenda de eventos futuros."""
from Simulador.etapa_1.modelos import Atencion


class GestorCola:
    def __init__(self, flota):
        self.flota = flota

    def recibir(self, estado, llamado):
        self.flota._validar_llamado(llamado)
        if llamado.recepcion_min != estado.minuto_actual:
            raise ValueError("La recepción debe incorporarse en su instante exacto.")
        if llamado.id in estado.atenciones:
            raise ValueError("Llamado repetido.")
        estado.atenciones[llamado.id] = Atencion(llamado)
        estado.cola.append(llamado.id)

    def ordenados(self, estado):
        def clave(identificador):
            llamado = estado.atenciones[identificador].llamado
            return (self.flota.catalogos.prioridades[llamado.prioridad_id].rango,
                    llamado.recepcion_min, llamado.id)
        return tuple(sorted(estado.cola, key=clave))

    def despachar_pendientes(self, estado, politica=None, notificar=None):
        """Devuelve despachos; solo retira de la cola asignaciones exitosas."""
        despachos = []
        unidades = ([u for u in estado.ambulancias.values() if u.disponible]
                    if politica is not None else None)
        for identificador in self.ordenados(estado):
            if unidades == []:
                break
            if politica is not None and not politica.evaluar(
                    estado, estado.atenciones[identificador], self.flota, notificar, unidades):
                continue
            despacho = self.flota.despachar(estado, identificador)
            if despacho is None:
                if politica is None:
                    break
                continue  # Cerrar tambien las retenciones restantes sin recurso.
            estado.cola.remove(identificador)
            despachos.append(despacho)
            if unidades is not None:
                unidades = [u for u in unidades if u.disponible]
        if unidades == []:
            for identificador in estado.cola:
                a = estado.atenciones[identificador]
                if a.inicio_retencion_min is not None and a.fin_retencion_min is None:
                    politica.evaluar(estado, a, self.flota, notificar, unidades)
        return tuple(despachos)
