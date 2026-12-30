import simpy

class MammoClinic_1SS(object):
    def __init__(self, env, num_checkin_staff, num_public_wait_room,
                 num_change_room,
                 num_gowned_wait_room,
                 num_scanner, num_us_machine, num_radiologist, rg,
                 num_consent_staff=None, *, service_sd_multiplier=1):
        # simulation env
        self.env = env
        self.rg = rg
        self.service_sd_multiplier = service_sd_multiplier

        # create list to hold timestamps dictionaries (one per pt)
        self.timestamps_list = []

        # creat resources
        self.checkin_staff = simpy.Resource(env, num_checkin_staff)
        self.public_wait_room = simpy.Resource(env, num_public_wait_room)
        self.consent_staff = simpy.Resource(env, num_consent_staff)
        self.change_room = simpy.Resource(env, num_change_room)
        self.gowned_wait_room = (
            simpy.Resource(env, num_gowned_wait_room) if num_gowned_wait_room != 0 else None
        )
        self.scanner = simpy.Resource(env, num_scanner)
        self.us_machine = simpy.Resource(env, num_us_machine)
        self.radiologist = ReaderPool(env, num_radiologist)

    def pt_checkin(self, patient):
        yield self.env.timeout(max(0.0, self.rg.normal(0.05, self.service_sd_multiplier * (0.01))))

    def use_public_wait_room(self, patient):
        yield self.env.timeout(max(0.0, self.rg.normal(0.17, self.service_sd_multiplier * (0.034))))

    def consent_patient(self, patient):
        yield self.env.timeout(max(0.0, self.rg.normal(0.17, self.service_sd_multiplier * (0.034))))

    def use_change_room(self, patient):
        yield self.env.timeout(max(0.0, self.rg.normal(0.03, self.service_sd_multiplier * (0.006))))

    def use_gowned_wait_room(self, patient):
        yield self.env.timeout(max(0.0, self.rg.normal(0.017, self.service_sd_multiplier * (0.0034))))

    def get_screen_mammo(self, patient):
        yield self.env.timeout(max(0.0, self.rg.normal(0.17, self.service_sd_multiplier * (0.034))))

    def get_dx_mammo(self, patient):
        yield self.env.timeout(max(0.0, self.rg.normal(0.50-0.083, self.service_sd_multiplier * (0.0834))))

    def get_dx_us(self, patient):
        yield self.env.timeout(max(0.0, self.rg.normal(0.50-0.083, self.service_sd_multiplier * (0.0834))))

    def get_us_guided_bx(self, patient):
        yield self.env.timeout(max(0.0, self.rg.normal(0.75, self.service_sd_multiplier * (0.15))))

    def get_mammo_guided_bx(self, patient):
        yield self.env.timeout(max(0.0, self.rg.normal(0.75, self.service_sd_multiplier * (0.15))))

    def get_screen_us(self, patient):
        yield self.env.timeout(max(0.0, self.rg.normal(0.25, self.service_sd_multiplier * (0.05))))

    def get_mri_guided_bx(self, patient):
        yield self.env.timeout(max(0.0, self.rg.normal(0.5, self.service_sd_multiplier * (0.1))))

    def review_hours(self):
        return max(0.0, self.rg.normal(0.083, self.service_sd_multiplier * 0.017))

    def rad_review(self, patient):
        yield self.env.timeout(self.review_hours())


class RemoteRequest(simpy.resources.resource.Request):
    """Reserve the specific eligible reader selected by the router."""
    def __init__(self, pool, number):
        self.number = number
        super().__init__(pool)



class ReaderPool(simpy.Resource):
    """Local and remote requests occupy the very same reader slots."""
    router = None

    def _do_put(self, request):
        if self.count < self.capacity:
            busy = {active.reader for active in self.users}
            if isinstance(request, RemoteRequest):
                if request.number in busy or not 1 <= request.number <= self.capacity:
                    raise RuntimeError('Remote reader unavailable')
                request.reader = request.number
            else:
                request.reader = next(i for i in range(1, self.capacity + 1) if i not in busy)
        return super()._do_put(request)

    def _do_get(self, release):
        # SimPy grants queued local work before this notification.
        if self.router is not None and self.router.available is not None:
            release.callbacks.append(self.router.notify)
        return super()._do_get(release)


class ReaderRouter:
    """Choose a local reader first, then the site with most idle readers."""
    def __init__(self, env, pools, windows=None):
        self.windows = windows
        if windows is not None:
            for start in sorted(set(a for calendar in windows.values() for a,b in calendar if b>a and a>env.now)):
                env.timeout(start-env.now).callbacks.append(self.notify)
        self.env = env
        self.pools = pools
        self.available = None
        for pool in pools.values():
            pool.router = self

    def notify(self, release):
        if self.available is not None:
            event, self.available = self.available, None
            event.succeed()

    def eligible(self, site, duration):
        pool = self.pools[site]
        if pool.queue or pool.count == pool.capacity:
            return []
        busy = {r.reader for r in pool.users}
        now = self.env.now
        free = []
        for number in range(1, pool.capacity+1):
            if number in busy:
                continue
            if self.windows is not None:
                if not any(start <= now < end and now+duration <= end
                           for start,end in self.windows[site,number]):
                    continue
            free.append(number)
        return free

    def reserve(self, home, duration=0.0):
        # Keep the local queue position while waiting for a remote opening.
        local = self.pools[home].request()
        if local.triggered:
            yield local
            return home,local
        while not local.triggered:
            options = []
            for site in self.pools:
                if site != home:
                    free = self.eligible(site,duration)
                    if free:
                        options.append((-len(free),site,free[0]))
            if options:
                _,chosen,number = min(options)
                local.cancel()
                remote = RemoteRequest(self.pools[chosen],number)
                yield remote
                return chosen,remote
            if self.available is None:
                self.available = self.env.event()
            yield local | self.available
        return home,local
