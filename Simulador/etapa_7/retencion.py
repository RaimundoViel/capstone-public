"""Protección por eventos, con un único episodio y vencimiento fijo por llamado."""
import json
from pathlib import Path


class PoliticaRetencion:
    def __init__(self, parametros=None):
        ruta = Path(__file__).resolve().parents[1] / "parametros" / "retencion.json"
        self.parametros = json.loads(ruta.read_text(encoding="utf-8")) if parametros is None else parametros
        p = self.parametros
        if (set(p) != {"umbrales", "reservas", "topes", "radio_km"}
                or len(p["umbrales"]) != 5 or p["radio_km"] != 7
                or p["umbrales"] != [[22, 46], [25, 52], [27, 55], [30, 60], [20, 44]]
                or p["reservas"] != {"Alerta": [30, 2], "Crítico": [45, 3]}
                or p["topes"] != {"Alerta": [3, 6], "Crítico": [6, 12]}):
            raise ValueError("Parámetros de retención incompatibles con las reglas del problema.")

    def clasificar(self, bloque, disponibles):
        critico, alerta = self.parametros["umbrales"][bloque - 1]
        return "Crítico" if disponibles <= critico else "Alerta" if disponibles <= alerta else "Normal"

    def evaluar(self, estado, atencion, flota, notificar, unidades=None):
        """True permite intentar despacho; notificar registra/programa transiciones."""
        a, t = atencion, estado.minuto_actual
        rango = flota.catalogos.prioridades[a.llamado.prioridad_id].rango
        if rango <= 3 or a.fin_retencion_min is not None:
            return True
        if unidades is None:
            unidades = [u for u in estado.ambulancias.values() if u.disponible]
        nivel = self.clasificar(flota.catalogos.bloque_en(t), len(unidades))
        causa_fin = None
        if a.inicio_retencion_min is not None:
            if not unidades:
                causa_fin = "sin_recurso"
            elif t >= a.vencimiento_retencion_min:
                causa_fin = "tope"
        if causa_fin is None:
            motivo = None
            if unidades and nivel != "Normal":
                global_min, local_min = self.parametros["reservas"][nivel]
                if len(unidades) - 1 < global_min:
                    motivo = "reserva_global"
                elif any(flota.catalogos.prioridades[estado.atenciones[i].llamado.prioridad_id].rango <= 3
                         for i in estado.cola):
                    motivo = "cola_urgente"
                else:
                    paciente = a.llamado.posicion
                    def dentro(posicion):
                        return abs(posicion.x - paciente.x) + abs(posicion.y - paciente.y) <= self.parametros["radio_km"]
                    locales = sum(dentro(u.retorno.posicion_en(t) if u.retorno else u.posicion) for u in unidades)
                    # Si sobran unidades locales, cualquier candidato preserva la reserva.
                    if locales < local_min:
                        motivo = "reserva_local"
                    elif locales == local_min:
                        candidato = flota.seleccionar_ambulancia(estado, a.llamado)
                        if dentro(candidato.ruta.origen):
                            motivo = "reserva_local"
            if motivo is not None:
                if a.inicio_retencion_min is None:
                    a.inicio_retencion_min = t
                    a.estado_inicio_retencion = nivel
                    a.motivo_retencion = motivo
                    a.vencimiento_retencion_min = t + self.parametros["topes"][nivel][rango - 4]
                    notificar("inicio_retencion", a)
                return False
            causa_fin = "cesa_proteccion"
        if a.inicio_retencion_min is not None:
            a.fin_retencion_min = t
            a.motivo_fin_retencion = causa_fin
            notificar("fin_retencion", a)
        return True
