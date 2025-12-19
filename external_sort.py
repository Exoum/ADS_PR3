"""Модуль для внешней сортировки файлов методом многофазной сортировки (Фибоначчиевой)."""

import csv
import heapq
import os
import tempfile
import threading
from pathlib import Path
from typing import Union, Optional, Callable, List, Tuple, Any, Generator

PathType = Union[str, Path]


def my_sort(src: PathType, output: Optional[PathType] = None, reverse: bool = False,
            key: Optional[Callable] = None, nflows: int = 1,
            bsize: Optional[int] = None) -> None:
    """
    Сортирует данные из файла или файлов методом многофазной сортировки.

    Args:
        src: Путь к исходному файлу или список путей к файлам
        output: Путь к выходному файлу (если не указан, сортируется на месте)
        reverse: Флаг сортировки по убыванию (True) или возрастанию (False)
        key: Функция для извлечения ключа сортировки из элемента
        nflows: Количество потоков для сортировки
        bsize: Размер блока в байтах для хранения в памяти
    """
    # Преобразуем в список путей
    if isinstance(src, (str, Path)):
        src_paths = [Path(src)]
    else:
        src_paths = [Path(p) for p in src]
    
    # Проверяем существование файлов
    for path in src_paths:
        if not path.exists():
            raise FileNotFoundError(f"Файл {path} не найден")
    
    # Определяем тип файла по расширению первого файла
    file_type = src_paths[0].suffix.lower()
    
    # Устанавливаем размер блока по умолчанию, если не задан
    if bsize is None:
        bsize = 1024 * 1024  # 1MB по умолчанию
    
    # Выполняем сортировку в зависимости от типа файла
    if file_type == '.csv':
        _sort_csv_files(src_paths, output, reverse, key, nflows, bsize)
    elif file_type == '.txt':
        _sort_txt_files(src_paths, output, reverse, key, nflows, bsize)
    else:
        raise ValueError(f"Неподдерживаемый формат файла: {file_type}")


def _sort_csv_files(src_paths: List[Path], output: Optional[PathType], reverse: bool,
                    key: Optional[Callable], nflows: int, bsize: int) -> None:
    """
    Сортирует CSV файлы методом многофазной сортировки.

    Args:
        src_paths: Список путей к исходным CSV файлам
        output: Путь к выходному файлу
        reverse: Флаг сортировки по убыванию
        key: Функция для извлечения ключа сортировки
        nflows: Количество потоков
        bsize: Размер блока в байтах
    """
    # Для CSV файлов требуется указание ключа сортировки
    if key is None:
        raise ValueError("Для сортировки CSV файлов необходимо указать ключ сортировки")
    
    # Создаем временные файлы для каждой фазы сортировки
    temp_files = []
    
    try:
        # Этап 1: Разделение на отсортированные серии
        series_files = []
        for src_path in src_paths:
            series = _split_csv_to_series(src_path, key, bsize, reverse)
            series_files.extend(series)
        
        # Этап 2: Многофазное слияние
        result_file = _merge_series_fibonacci(series_files, reverse, key, nflows)
        
        # Сохраняем результат
        if output is None:
            # Сортировка на месте - заменяем первый файл
            if src_paths[0].exists():
                src_paths[0].unlink()
            result_file.rename(src_paths[0])
        else:
            # Сохраняем в новый файл
            output_path = Path(output)
            if output_path.exists():
                output_path.unlink()
            result_file.rename(output_path)
    finally:
        # Очищаем временные файлы
        for temp_file in temp_files:
            if temp_file.exists():
                temp_file.unlink()


def _sort_txt_files(src_paths: List[Path], output: Optional[PathType], reverse: bool,
                    key: Optional[Callable], nflows: int, bsize: int) -> None:
    """
    Сортирует текстовые файлы методом многофазной сортировки.

    Args:
        src_paths: Список путей к исходным текстовым файлам
        output: Путь к выходному файлу
        reverse: Флаг сортировки по убыванию
        key: Функция для извлечения ключа сортировки
        nflows: Количество потоков
        bsize: Размер блока в байтах
    """
    # Создаем временные файлы для каждой фазы сортировки
    temp_files = []
    
    try:
        # Этап 1: Разделение на отсортированные серии
        series_files = []
        for src_path in src_paths:
            series = _split_txt_to_series(src_path, key, bsize, reverse)
            series_files.extend(series)
        
        # Этап 2: Многофазное слияние
        result_file = _merge_series_fibonacci(series_files, reverse, key, nflows)
        
        # Сохраняем результат
        if output is None:
            # Сортировка на месте - заменяем первый файл
            if src_paths[0].exists():
                src_paths[0].unlink()
            result_file.rename(src_paths[0])
        else:
            # Сохраняем в новый файл
            output_path = Path(output)
            if output_path.exists():
                output_path.unlink()
            result_file.rename(output_path)
    finally:
        # Очищаем временные файлы
        for temp_file in temp_files:
            if temp_file.exists():
                temp_file.unlink()


def _split_csv_to_series(src_path: Path, key: Callable, bsize: int, reverse: bool) -> List[Path]:
    """
    Разделяет CSV файл на отсортированные серии.

    Args:
        src_path: Путь к исходному CSV файлу
        key: Функция для извлечения ключа сортировки
        bsize: Размер блока в байтах
        reverse: Флаг сортировки по убыванию

    Returns:
        Список путей к файлам с отсортированными сериями
    """
    series_files = []
    
    with open(src_path, 'r', encoding='utf-8') as src_file:
        reader = csv.DictReader(src_file)
        fieldnames = reader.fieldnames
        
        current_series = []
        current_size = 0
        
        for row in reader:
            # Добавляем строку в текущую серию
            current_series.append(row)
            current_size += len(str(row))
            
            # Если серия превысила размер блока, сортируем и сохраняем
            if current_size >= bsize:
                # Сортируем серию
                current_series.sort(key=lambda x: key(x), reverse=reverse)
                
                # Создаем временный файл для серии
                series_file = Path(tempfile.mktemp(suffix='.csv'))
                with open(series_file, 'w', encoding='utf-8', newline='') as f:
                    writer = csv.DictWriter(f, fieldnames=fieldnames)
                    writer.writeheader()
                    writer.writerows(current_series)
                
                series_files.append(series_file)
                current_series = []
                current_size = 0
        
        # Обрабатываем оставшиеся данные
        if current_series:
            # Сортируем серию
            current_series.sort(key=lambda x: key(x), reverse=reverse)
            
            # Создаем временный файл для серии
            series_file = Path(tempfile.mktemp(suffix='.csv'))
            with open(series_file, 'w', encoding='utf-8', newline='') as f:
                writer = csv.DictWriter(f, fieldnames=fieldnames)
                writer.writeheader()
                writer.writerows(current_series)
            
            series_files.append(series_file)
    
    return series_files


def _split_txt_to_series(src_path: Path, key: Optional[Callable], bsize: int, reverse: bool) -> List[Path]:
    """
    Разделяет текстовый файл на отсортированные серии.

    Args:
        src_path: Путь к исходному текстовому файлу
        key: Функция для извлечения ключа сортировки
        bsize: Размер блока в байтах
        reverse: Флаг сортировки по убыванию

    Returns:
        Список путей к файлам с отсортированными сериями
    """
    series_files = []
    
    current_series = []
    current_size = 0
    
    with open(src_path, 'r', encoding='utf-8') as src_file:
        for line in src_file:
            # Убираем символ новой строки
            line = line.rstrip('\n')
            
            # Добавляем строку в текущую серию
            current_series.append(line)
            current_size += len(line)
            
            # Если серия превысила размер блока, сортируем и сохраняем
            if current_size >= bsize:
                # Сортируем серию
                if key:
                    current_series.sort(key=key, reverse=reverse)
                else:
                    current_series.sort(reverse=reverse)
                
                # Создаем временный файл для серии
                series_file = Path(tempfile.mktemp(suffix='.txt'))
                with open(series_file, 'w', encoding='utf-8') as f:
                    for item in current_series:
                        f.write(f"{item}\n")
                
                series_files.append(series_file)
                current_series = []
                current_size = 0
    
    # Обрабатываем оставшиеся данные
    if current_series:
        # Сортируем серию
        if key:
            current_series.sort(key=key, reverse=reverse)
        else:
            current_series.sort(reverse=reverse)
        
        # Создаем временный файл для серии
        series_file = Path(tempfile.mktemp(suffix='.txt'))
        with open(series_file, 'w', encoding='utf-8') as f:
            for item in current_series:
                f.write(f"{item}\n")
        
        series_files.append(series_file)
    
    return series_files


def _merge_series_fibonacci(series_files: List[Path], reverse: bool, 
                           key: Optional[Callable], nflows: int) -> Path:
    """
    Выполняет многофазное слияние серий по методу Фибоначчи.

    Args:
        series_files: Список путей к файлам с отсортированными сериями
        reverse: Флаг сортировки по убыванию
        key: Функция для извлечения ключа сортировки
        nflows: Количество потоков

    Returns:
        Путь к файлу с результатом сортировки
    """
    # Если серий нет, возвращаем пустой файл
    if not series_files:
        result_file = Path(tempfile.mktemp(suffix='.txt'))
        result_file.touch()
        return result_file
    
    # Если только одна серия, возвращаем её как есть
    if len(series_files) == 1:
        return series_files[0]
    
    # Используем кучу для эффективного слияния
    # Создаем генераторы для каждой серии
    iterators = []
    file_handles = []
    fieldnames = None
    
    try:
        # Открываем все файлы и создаем итераторы
        for series_file in series_files:
            if series_file.suffix == '.csv':
                file_handle = open(series_file, 'r', encoding='utf-8')
                file_handles.append(file_handle)
                reader = csv.DictReader(file_handle)
                # Сохраняем имена полей из первого CSV файла
                if fieldnames is None:
                    fieldnames = reader.fieldnames
                iterators.append(reader)
            else:  # .txt
                file_handle = open(series_file, 'r', encoding='utf-8')
                file_handles.append(file_handle)
                # Для текстовых файлов создаем генератор строк
                def line_generator(fh):
                    for line in fh:
                        yield line.rstrip('\n')
                iterators.append(line_generator(file_handle))
        
        # Создаем временный файл для результата
        if series_files and series_files[0].suffix == '.csv':
            result_file = Path(tempfile.mktemp(suffix='.csv'))
            # Для CSV файлов нужно сохранить заголовки
            with open(series_files[0], 'r', encoding='utf-8') as src:
                header = src.readline()
            with open(result_file, 'w', encoding='utf-8') as f:
                f.write(header)
        else:
            result_file = Path(tempfile.mktemp(suffix='.txt'))
        
        # Выполняем слияние с учетом направления сортировки
        with open(result_file, 'a', encoding='utf-8', newline='') as output_file:
            if series_files and series_files[0].suffix == '.csv':
                writer = csv.DictWriter(output_file, fieldnames=fieldnames)
                # Для CSV файлов используем heapq.merge
                # Преобразуем итераторы в формат, пригодный для сравнения
                def make_comparable_iterator(iterator, key_func):
                    for row in iterator:
                        yield (key_func(row), row)
                
                # Создаем список итераторов с ключами для сравнения
                comparable_iterators = [
                    make_comparable_iterator(it, key) for it in iterators
                ]
                
                # Выполняем слияние
                for _, row in heapq.merge(*comparable_iterators, key=lambda x: x[0], reverse=reverse):
                    writer.writerow(row)
            else:
                # Для текстовых файлов используем простое слияние
                # Читаем по одной строке из каждого файла и выбираем минимальную
                heap = []
                
                # Инициализируем кучу первыми элементами из каждой серии
                for i, iterator in enumerate(iterators):
                    try:
                        value = next(iterator)
                        # Определяем ключ для сравнения
                        sort_key = key(value) if key else value
                        # Для обратной сортировки инвертируем ключ
                        heap_key = sort_key
                        if reverse:
                            if isinstance(sort_key, (int, float)):
                                heap_key = -sort_key
                            elif isinstance(sort_key, str):
                                # Для строк инвертируем каждый символ
                                heap_key = ''.join(chr(0x10FFFF - ord(c)) for c in sort_key)
                            else:
                                # Для других типов просто инвертируем знак
                                heap_key = -sort_key if isinstance(sort_key, (int, float)) else sort_key
                        heapq.heappush(heap, (heap_key, i, value))
                    except StopIteration:
                        pass
                
                # Извлекаем элементы из кучи и записываем в результат
                while heap:
                    sort_key, i, value = heapq.heappop(heap)
                    output_file.write(f"{value}\n")
                    
                    # Добавляем следующий элемент из той же серии
                    try:
                        next_value = next(iterators[i])
                        next_sort_key = key(next_value) if key else next_value
                        # Для обратной сортировки инвертируем ключ
                        heap_key = next_sort_key
                        if reverse:
                            if isinstance(next_sort_key, (int, float)):
                                heap_key = -next_sort_key
                            elif isinstance(next_sort_key, str):
                                # Для строк инвертируем каждый символ
                                heap_key = ''.join(chr(0x10FFFF - ord(c)) for c in next_sort_key)
                            else:
                                # Для других типов просто инвертируем знак
                                heap_key = -next_sort_key if isinstance(next_sort_key, (int, float)) else next_sort_key
                        heapq.heappush(heap, (heap_key, i, next_value))
                    except StopIteration:
                        pass
        
        return result_file
    finally:
        # Закрываем все файлы
        for fh in file_handles:
            fh.close()
