"""Present the final verification separately from discarded calculation attempts."""

TITLES={'intersection':'Пересечения','overlap':'Наложения','duplicate':'Дубли',
        'short':'Короткие сегменты','open':'Открытые контуры','spike':'Возвраты',
        'join_backtracking':'Стык с возвратом','join_different_color':'Стыки разных цветов',
        'join_different_style':'Разное оформление','join_ambiguous':'Неоднозначные стыки',
        'join_validation_rejected':'Стыки не прошли проверку'}


def describe(response, excluded=(), zero_count=0):
    # Never infer a clean final file from a successful retry alone.
    post=response.get('postcheck',{})
    counts=response.get('issue_counts',{})
    has_notes=any(counts.values()) or bool(post.get('issues'))
    if not post.get('complete') or response.get('blocked_export'):
        summary='Проверка итогового DXF не завершена. Файл не сохранён.'
    elif has_notes:
        summary='Итоговый DXF проверен. Есть замечания.'
    else:
        summary='Итоговый DXF проверен. Ошибок не найдено.'
    main=[summary]
    if has_notes:
        notes='; '.join(f'{TITLES.get(k,k)}: {n}' for k,n in counts.items() if n)
        main.append('Замечания исходной геометрии и DXF: '+(notes or 'см. список замечаний')+'.')
    if excluded:
        main.append('Исключено объектов: '+str(len(excluded))+'. '+
                    '; '.join(sorted({str(i.get('layer',''))+': '+str(i.get('reason','')) for i in excluded})))
    lr=response.get('loop_repair',{})
    if lr.get('applied'):
        state='В подготовленном DXF эти петли устранены.' if post.get('complete') and not response.get('blocked_export') else 'Исправление подготовлено; итоговая проверка ещё не завершена.'
        main.append(f"В исходном чертеже найдены возвратные петли: {lr['applied']}. "+state+' Исходный CDR не изменён.')
    if zero_count:
        main.append(f'Найдено нулевых сегментов: {zero_count}. Предлагается отделить их на непечатный слой _DXF_ZERO__ с метками, без изменения остальной геометрии. Ctrl+Z отменяет перенос.')
    if has_notes and response.get('suggestions'):
        main.append('Что можно сделать:\n'+'\n'.join(response['suggestions']))
    if zero_count:
        main.append('Применить перечисленные исправления и сохранить DXF'+(' с указанными замечаниями?' if has_notes else '?'))
    elif lr.get('applied'):
        main.append('Сохранить проверенный DXF'+(' с указанными замечаниями?' if has_notes else '?'))
    else:
        main.append('Сохранить DXF'+(' с указанными замечаниями?' if has_notes else '?'))

    jr=response.get('join_report',{});dg=response.get('dxf_geometry',{});rr=response.get('route_report',{})
    details=[f"Контуров: {response['contours']}. Сегменты исходных кривых: {response['segments_before']} → {response['segments_after']}.",
             f"Соединений: {jr.get('joined',0)}; замыканий: {jr.get('closed',0)}; оставшихся близких стыков: {len(response.get('remaining_join_pairs',[]))}.",
             f"Вершин DXF: {dg.get('vertices',0)}; дуговых участков: {dg.get('arcs',0)}. Холостой путь внутри слоёв: {rr.get('travel_before_mm',0):.1f} → {rr.get('travel_after_mm',0):.1f} мм."]
    if lr.get('applied'):
        details.append(f"Исправлено исходных возвратных петель: {lr['applied']}; наибольшая — {lr['max_diameter_mm']:.3f} мм по диагонали. Сохранены внешние участки кривой, замкнутость и слой.")
    guards=response.get('geometry_guard',[])
    if guards:
        details.append(f'Промежуточные изменения / записи отклонены: {len(guards)}. Причины: '+
                       '; '.join(sorted({d['reason'] for d in guards}))+'. Эти попытки не приняты; результат последней записи указан в основном сообщении.')
    contacts=response.get('verified_source_contacts',[])
    if contacts:
        details.append(f'Точно подтверждены исходные примыкания ветвей гравировки: {len(contacts)}. '+
                       'Корни пересечений вычислены на исходных кривых Безье; контакт ограничен точкой у открытого конца. '+
                       f'Максимальное расстояние от исходного конца: {max(c["source_tip_distance_mm"] for c in contacts):.6f} мм. '+
                       'Эти места остаются в списке замечаний; они не являются новыми петлями после записи DXF.')
    fallback=response.get('arc_fallback',{})
    if fallback.get('contours'):
        method='дуги' if fallback['method']=='refined_arcs' else f"дуги: {fallback['arc_contours']}; резервные отрезки: {fallback['line_contours']}" if fallback['method']=='mixed' else 'отрезки'
        details.append(f"Запись уточнена для {fallback['contours']} подконтуров: {method}, минимальный допуск {fallback['tolerance_mm']:g} мм.")
    return summary,'\n\n'.join(main),'\n\n'.join(details)
