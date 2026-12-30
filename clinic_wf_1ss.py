"""SimPy pathway adapted from the NC 1SS workflow."""


def get_exam_1ss(env, patient, clinic, recall_dx, *, planned_visit, planned_recall, sharing=False, router=None, site=None, trace=None):
    # A moved appointment is never counted a second time.
    if recall_dx or not planned_visit.will_attend:
        return
    arrival = env.now
    exam = planned_visit.exam_type
    waiting = 0.0

    def acquire(resource):
        nonlocal waiting
        start = env.now
        request = resource.request()
        yield request
        waiting += env.now - start
        return request

    def service(resource, procedure):
        with (yield from acquire(resource)):
            yield from procedure(patient)

    def diagnostic(kind, same_day=False):
        nonlocal waiting
        # Keep the machine until the reader finishes each component.
        procedures = []
        if kind in ('dx mammo', 'dx mammo us'):
            procedures.append((clinic.scanner, clinic.get_dx_mammo))
        if kind in ('dx us', 'dx mammo us'):
            procedures.append((clinic.us_machine, clinic.get_dx_us))
        if not procedures:
            raise ValueError(kind)
        for machine, procedure in procedures:
            with (yield from acquire(machine)):
                yield from procedure(patient)
                if not same_day:
                    yield from service(clinic.radiologist, clinic.rad_review)
                    continue
                ready = env.now
                # Draw once before dispatch, so the entire read must fit.
                duration = clinic.review_hours()
                if sharing:
                    reader_site, request = yield from router.reserve(site, duration)
                else:
                    reader_site = site
                    request = clinic.radiologist.request()
                    yield request
                with request:
                    start = env.now
                    delay = start - ready
                    yield env.timeout(duration)
                    if trace is not None:
                        trace.append((patient, 'MG' if machine is clinic.scanner else 'US',
                                      site, reader_site, request.reader, ready, start, env.now))
                waiting += delay

    yield from service(clinic.checkin_staff, clinic.pt_checkin)
    if exam == 'mri-guided bx':
        yield from service(clinic.radiologist, clinic.get_mri_guided_bx)
        yield from diagnostic('dx mammo')
    elif exam != 'mri':
        # Ordinary MRI uses separate resources in the original model.
        yield from service(clinic.public_wait_room, clinic.use_public_wait_room)
        if exam in ('us bx', 'mammo bx'):
            yield from service(clinic.consent_staff, clinic.consent_patient)
        yield from service(clinic.change_room, clinic.use_change_room)
        if clinic.gowned_wait_room is not None:
            yield from service(clinic.gowned_wait_room, clinic.use_gowned_wait_room)

        if exam == 'screen':
            yield from service(clinic.scanner, clinic.get_screen_mammo)
            if planned_recall is not None:
                kind = planned_recall.visit.exam_type
                yield from diagnostic(kind, same_day=True)
                exam = 'screen + ' + kind
        elif exam == 'screen us':
            yield from service(clinic.us_machine, clinic.get_screen_us)
        elif exam == 'us bx':
            with (yield from acquire(clinic.us_machine)):
                yield from service(clinic.radiologist, clinic.get_us_guided_bx)
            yield from diagnostic('dx mammo')
        elif exam == 'mammo bx':
            with (yield from acquire(clinic.scanner)):
                with (yield from acquire(clinic.radiologist)):
                    yield from clinic.get_mammo_guided_bx(patient)
                    yield from clinic.get_dx_mammo(patient)
                    yield from clinic.rad_review(patient)
        else:
            yield from diagnostic(exam)
        yield from service(clinic.change_room, clinic.use_change_room)

    clinic.timestamps_list.append(dict(
        patient_id=patient, patient_type=exam, arrival_ts=arrival,
        exit_system_ts=env.now, wait_minutes=waiting * 60,
        dx_hour=int(planned_recall.visit.arrival) + 7 if planned_recall else None,
    ))
