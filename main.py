import eel
import json
import os
from deep_translator import GoogleTranslator

# Инициализация Eel
eel.init('web')

@eel.expose
def py_translate_batch(texts, target_lang='en'):
    """
    Принимает словарь текстов для перевода.
    Возвращает словарь с переведенными текстами.
    """
    translated_texts = {}
    translator = GoogleTranslator(source='auto', target=target_lang)
    for key, text in texts.items():
        if text and text.strip():
            try:
                translated_texts[key] = translator.translate(text)
            except Exception as e:
                print(f"Ошибка перевода для '{key}': {e}")
                translated_texts[key] = text # Возвращаем оригинал в случае ошибки
        else:
            translated_texts[key] = text
    return translated_texts

@eel.expose
def py_translate_single(text, target_lang='en'):
    """
    Принимает одну строку для перевода.
    Возвращает переведенную строку.
    """
    if text and text.strip():
        try:
            translator = GoogleTranslator(source='auto', target=target_lang)
            return translator.translate(text)
        except Exception as e:
            print(f"Ошибка перевода для текста '{text[:20]}...': {e}")
            return text # Возвращаем оригинал в случае ошибки
    return text


@eel.expose
def py_save_preset(name, data):
    presets = py_load_presets()
    presets[name] = data
    with open('presets.json', 'w', encoding='utf-8') as f:
        json.dump(presets, f, ensure_ascii=False, indent=4)

@eel.expose
def py_load_presets():
    if os.path.exists('presets.json'):
        try:
            with open('presets.json', 'r', encoding='utf-8') as f:
                return json.load(f)
        except json.JSONDecodeError:
            print("Ошибка: не удалось декодировать presets.json")
            return {}
    return {}

@eel.expose
def py_get_vocab():
    vocab_path = 'data/vocab.json'
    if os.path.exists(vocab_path):
        try:
            with open(vocab_path, 'r', encoding='utf-8') as f:
                return json.load(f)
        except json.JSONDecodeError:
            print(f"Ошибка: не удалось декодировать {vocab_path}")
            return {}
    return {}

# Запуск приложения
if __name__ == '__main__':
    eel.start('prompt_builder.html', size=(1280, 800))