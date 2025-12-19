"""Скрипт для запуска функции my_sort из командной строки."""

import argparse
import sys
from pathlib import Path
from external_sort import my_sort

def main():
    parser = argparse.ArgumentParser(description='Сортировка файлов методом многофазной сортировки')
    parser.add_argument('src', help='Путь к исходному файлу или список путей к файлам')
    parser.add_argument('-o', '--output', help='Путь к выходному файлу (если не указан, сортируется на месте)')
    parser.add_argument('-r', '--reverse', action='store_true', help='Сортировка по убыванию')
    parser.add_argument('-k', '--key', help='Ключ для сортировки CSV файлов (например, "column_name")')
    parser.add_argument('-n', '--nflows', type=int, default=1, help='Количество потоков для сортировки')
    parser.add_argument('-b', '--bsize', type=int, help='Размер блока в байтах для хранения в памяти')
    
    args = parser.parse_args()
    
    # Обрабатываем список файлов
    src_files = args.src.split(',')
    if len(src_files) == 1:
        src = src_files[0]
    else:
        src = src_files
    
    # Обрабатываем ключ для сортировки
    key_func = None
    if args.key:
        # Для простоты создаем функцию, которая извлекает значение по ключу
        key_func = lambda x: x[args.key]
    
    # Вызываем функцию сортировки
    try:
        my_sort(
            src=src,
            output=args.output,
            reverse=args.reverse,
            key=key_func,
            nflows=args.nflows,
            bsize=args.bsize
        )
        print("Сортировка завершена успешно")
    except Exception as e:
        print(f"Ошибка при сортировке: {e}", file=sys.stderr)
        sys.exit(1)

if __name__ == "__main__":
    main()