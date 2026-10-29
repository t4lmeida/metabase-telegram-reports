"""Cálculo dos períodos usados nos relatórios do bot (hoje, ontem, semanas, meses)."""
import datetime

# código -> (emoji do botão, rótulo)
PERIODOS = {
    "hoje": ("📅", "Hoje"),
    "ontem": ("⏪", "Ontem"),
    "semana_atual": ("📊", "Semana atual"),
    "semana_passada": ("📊", "Semana passada"),
    "mes_atual": ("📈", "Mês atual"),
    "mes_passado": ("📈", "Mês passado"),
}


def calcular_periodo(codigo, hoje=None):
    """Devolve (data_inicial, data_final) como datetime.date. Semana vai de domingo a sábado."""
    hoje = hoje or datetime.date.today()

    if codigo == "hoje":
        return hoje, hoje
    if codigo == "ontem":
        ontem = hoje - datetime.timedelta(days=1)
        return ontem, ontem
    # weekday(): segunda=0 ... domingo=6  ->  dias desde o último domingo
    dias_desde_domingo = (hoje.weekday() + 1) % 7
    if codigo == "semana_atual":
        return hoje - datetime.timedelta(days=dias_desde_domingo), hoje
    if codigo == "semana_passada":
        inicio = hoje - datetime.timedelta(days=dias_desde_domingo + 7)  # domingo anterior
        return inicio, inicio + datetime.timedelta(days=6)               # até o sábado
    if codigo == "mes_atual":
        return hoje.replace(day=1), hoje
    if codigo == "mes_passado":
        fim = hoje.replace(day=1) - datetime.timedelta(days=1)
        return fim.replace(day=1), fim
    raise ValueError(f"Período desconhecido: {codigo}")


def formatar_intervalo(inicio, fim):
    if inicio == fim:
        return inicio.strftime("%d/%m/%Y")
    return f"{inicio.strftime('%d/%m/%Y')} a {fim.strftime('%d/%m/%Y')}"
