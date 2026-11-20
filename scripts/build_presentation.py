from pathlib import Path

from PIL import Image
from playwright.sync_api import sync_playwright
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.util import Inches, Pt


ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "presentation-assets"
OUTPUT = ROOT / "Цифровой_улей_презентация_Табаквские_прогеры.pptx"
ASSETS.mkdir(exist_ok=True)

with sync_playwright() as playwright:
    browser = playwright.chromium.launch(headless=True)
    page = browser.new_page(viewport={"width": 1440, "height": 1000}, device_scale_factor=1)
    for route, name in [("/", "dashboard"), ("/apiary", "apiary"), ("/risks", "risks")]:
        page.goto(f"http://127.0.0.1:3000{route}", wait_until="networkidle", timeout=90000)
        page.wait_for_timeout(2200)
        page.screenshot(path=str(ASSETS / f"{name}.png"), full_page=False)
        print(route, "screenshot captured")
    browser.close()

prs = Presentation()
prs.slide_width = Inches(13.333)
prs.slide_height = Inches(7.5)
blank = prs.slide_layouts[6]
ORANGE = RGBColor(255, 79, 18)
INK = RGBColor(32, 39, 36)
MUTED = RGBColor(96, 107, 101)
GREEN = RGBColor(47, 119, 78)
PALE = RGBColor(246, 248, 245)
WHITE = RGBColor(255, 255, 255)


def text(slide, value, x, y, w, h, size=18, color=INK, bold=False, font="Aptos"):
    box = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    frame = box.text_frame
    frame.clear()
    frame.word_wrap = True
    frame.margin_left = Pt(0)
    frame.margin_right = Pt(0)
    frame.margin_top = Pt(0)
    frame.margin_bottom = Pt(0)
    for index, line in enumerate(value.split("\n")):
        paragraph = frame.paragraphs[0] if index == 0 else frame.add_paragraph()
        paragraph.text = line
        paragraph.font.name = font
        paragraph.font.size = Pt(size)
        paragraph.font.bold = bold
        paragraph.font.color.rgb = color
        paragraph.space_after = Pt(7)
    return box


def shape(slide, x, y, w, h, color, radius=False):
    obj = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE if radius else MSO_SHAPE.RECTANGLE,
                                 Inches(x), Inches(y), Inches(w), Inches(h))
    obj.fill.solid()
    obj.fill.fore_color.rgb = color
    obj.line.fill.background()
    if radius:
        obj.adjustments[0] = 0.07
    return obj


def base(title, kicker="ЦИФРОВОЙ УЛЕЙ"):
    slide = prs.slides.add_slide(blank)
    slide.background.fill.solid()
    slide.background.fill.fore_color.rgb = PALE
    shape(slide, 0, 0, 0.16, 7.5, ORANGE)
    text(slide, kicker, 0.62, 0.38, 5.5, 0.28, 10, GREEN, True)
    text(slide, title, 0.62, 0.82, 12, 0.58, 27, INK, True)
    shape(slide, 0.62, 1.52, 0.55, 0.055, ORANGE)
    text(slide, f"ЦИФРОВОЙ УЛЕЙ   ·   {len(prs.slides):02d}", 10.0, 7.13, 2.75, 0.2, 8, MUTED)
    return slide


def bullet_list(slide, heading, items, x, y, width=5.3):
    text(slide, heading, x, y, width, 0.38, 17, GREEN, True)
    cy = y + 0.55
    for item in items:
        shape(slide, x, cy + 0.08, 0.11, 0.11, ORANGE, True)
        text(slide, item, x + 0.28, cy, width - 0.28, 0.58, 15, INK)
        cy += 0.72


def image_fit(slide, path, x, y, w, h):
    image = Image.open(path)
    iw, ih = image.size
    scale = min(w / iw, h / ih)
    sw, sh = iw * scale, ih * scale
    shape(slide, x - 0.05, y - 0.05, w + 0.1, h + 0.1, WHITE, True)
    slide.shapes.add_picture(str(path), Inches(x + (w - sw) / 2), Inches(y + (h - sh) / 2), Inches(sw), Inches(sh))


# 1. Cover
slide = prs.slides.add_slide(blank)
slide.background.fill.solid()
slide.background.fill.fore_color.rgb = INK
shape(slide, 0, 0, 0.22, 7.5, ORANGE)
shape(slide, 8.1, 0, 5.24, 7.5, GREEN)
image_fit(slide, ASSETS / "dashboard.png", 8.42, 1.18, 4.36, 4.82)
text(slide, "ЦИФРОВОЙ УЛЕЙ", 0.86, 0.84, 6.8, 0.35, 14, ORANGE, True)
text(slide, "Пасека под\nконтролем", 0.86, 1.72, 7.0, 1.85, 37, WHITE, True)
text(slide, "Цифровая платформа мониторинга и управления пасекой", 0.9, 4.02, 6.5, 0.86, 20, RGBColor(221, 230, 223))
shape(slide, 0.9, 5.42, 2.45, 0.46, ORANGE, True)
text(slide, "ХАКАТОН-КЕЙС РОСТЕЛЕКОМА", 1.08, 5.54, 2.15, 0.16, 9, WHITE, True)
shape(slide, 3.5, 5.42, 2.25, 0.46, GREEN, True)
text(slide, "ТАБАКВСКИЕ ПРОГЕРЫ", 3.65, 5.54, 1.95, 0.16, 9, WHITE, True)
text(slide, "Мониторинг · аналитика · забота о пчёлах", 0.9, 6.53, 6.6, 0.3, 12, RGBColor(195, 207, 198))

# 2. Concept
slide = base("Концепция проекта")
text(slide, "Собрать данные о пасеке в одном рабочем пространстве: от показаний датчиков до ежедневных решений пчеловода.", 0.75, 1.95, 5.0, 1.68, 23, INK, True)
bullet_list(slide, "Одна платформа для разных задач", [
    "Владелец видит состояние пасек и ульев",
    "Работник получает задания и отмечает результат",
    "Пчеловод анализирует тревоги, записи и внешние риски",
    "Маркетплейс «Твой улей» помогает находить пасеки для аренды",
], 6.3, 1.95, 6.0)

# 3. Goal and objectives
slide = base("Цель и задачи")
shape(slide, 0.75, 1.92, 4.0, 4.55, INK, True)
text(slide, "ЦЕЛЬ", 1.08, 2.25, 2.5, 0.3, 12, ORANGE, True)
text(slide, "Помочь пчеловоду раньше замечать проблемы и принимать решения на основе данных о пасеке.", 1.08, 2.82, 3.2, 2.04, 23, WHITE, True)
bullet_list(slide, "Ключевые задачи", [
    "Собирать и наглядно показывать показания датчиков",
    "Рассчитывать индекс благополучия пчёл от 0 до 5",
    "Выявлять отклонения и сообщать о тревогах",
    "Вести журнал работ и календарь задач",
    "Учитывать погоду и зарегистрированные обработки рядом",
], 5.35, 1.98, 6.95)

# 4. Capabilities and screenshot
slide = base("Возможности веб-платформы")
bullet_list(slide, "Мониторинг и работа", [
    "Семь показателей: температура, влажность, CO₂, вес, звук, наклон и крышка",
    "Карточка улья, графики истории и индекс благополучия",
    "Тревоги, журнал, голосовой ввод и календарь осмотров",
    "Схема пасеки, карта рисков и данные о погоде",
    "Рабочие задания, смены и фотоотчёты",
], 0.8, 1.95, 5.2)
image_fit(slide, ASSETS / "dashboard.png", 6.45, 1.95, 5.95, 4.7)
text(slide, "Главная панель приложения · реальные демо-данные", 6.5, 6.72, 5.8, 0.24, 10, MUTED)

# 5. Tech foundation
slide = base("Техническая база")
image_fit(slide, ASSETS / "apiary.png", 0.78, 1.92, 6.0, 4.75)
text(slide, "Состав системы", 7.2, 1.98, 4.9, 0.38, 18, GREEN, True)
bullet_list(slide, "", [
    "Интерфейс: Next.js и TypeScript",
    "API: Python и FastAPI",
    "Хранилище: SQLite",
    "Симулятор формирует телеметрию и отправляет её в API",
    "Веб-приложения владельца и работника доступны в локальной сети",
], 7.2, 2.52, 5.1)

# 6. Structure and safety
slide = base("Структура платформы и внешние риски")
image_fit(slide, ASSETS / "risks.png", 0.78, 1.9, 6.2, 4.8)
bullet_list(slide, "Что входит в продукт", [
    "«Цифровой улей»: наблюдение за пасекой и организация работ",
    "«Твой улей»: каталог и аренда пасек",
    "Карта показывает зарегистрированные зоны обработок и предупреждения в радиусе до 3 км",
    "Интеграция с ФГИС «Меркурий» представлена демонстрационной заглушкой, без отправки официальных данных",
], 7.35, 1.95, 5.05)
text(slide, "Экран рисков · карта строится по введённым данным", 0.85, 6.78, 5.8, 0.2, 10, MUTED)

# 7. Team contribution and next steps
slide = base("Вклад команды и развитие проекта")
bullet_list(slide, "Реализованные направления", [
    "Сбор телеметрии, симулятор датчиков и API",
    "Аналитика состояния ульев, тренды и тревоги",
    "Веб-кабинеты владельца и работника",
    "Журнал, задачи, карта рисков и аренда пасек",
    "Голосовой ввод и демонстрационный документ «Меркурия»",
], 0.85, 1.95, 5.65)
shape(slide, 6.95, 1.95, 5.35, 4.4, WHITE, True)
text(slide, "Следующий этап", 7.35, 2.35, 4.4, 0.42, 19, GREEN, True)
text(slide, "Собрать и проверить Android-приложения владельца и работника на устройствах в общей Wi-Fi-сети.", 7.35, 3.05, 4.35, 1.35, 21, INK, True)
text(slide, "В репозитории зафиксированы направления работ, но нет подтверждённого распределения по именам участников; поэтому персональные роли не приписываются.", 7.35, 5.15, 4.35, 0.85, 11, MUTED)

# 8. Closing
slide = prs.slides.add_slide(blank)
slide.background.fill.solid()
slide.background.fill.fore_color.rgb = INK
shape(slide, 0, 0, 0.22, 7.5, ORANGE)
text(slide, "ЦИФРОВОЙ УЛЕЙ", 0.95, 0.9, 4.2, 0.32, 13, ORANGE, True)
text(slide, "Спасибо за внимание", 0.95, 2.14, 9.6, 0.9, 34, WHITE, True)
text(slide, "Пасека, где важные изменения видны вовремя.", 0.98, 3.45, 8.8, 0.58, 22, RGBColor(218, 228, 220))
shape(slide, 0.98, 5.0, 1.0, 0.06, GREEN)
text(slide, "ДЕМО: веб-платформа и API запускаются локально", 0.98, 5.38, 6.8, 0.34, 13, RGBColor(194, 207, 197))

prs.save(OUTPUT)
print(f"Saved {OUTPUT} ({len(prs.slides)} slides)")
