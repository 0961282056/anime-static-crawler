// Requires: settings, errors, schema, transport
const dataMethods = {
    isCurrentLoad(requestId) {
        return this._loadRequestId === requestId;
    },

    async fetchDatasetFromNetwork(cacheKey, signal) {
        const version = this.quarterVersions[cacheKey] || this.dataVersion;
        const expectedVersion = cacheKey === '__search_index__' ? null : this.quarterVersions[cacheKey];
        const url = cacheKey === '__search_index__' ? `search-index.json?v=${encodeURIComponent(version)}` : `data/${cacheKey}.json?v=${encodeURIComponent(version)}`;
        let lastError = null;
        const maxRetries = Number.isInteger(this.MAX_FETCH_RETRIES)
            ? Math.max(0, this.MAX_FETCH_RETRIES)
            : MAX_FETCH_RETRIES;
        const retryDelays = Array.isArray(this.RETRY_DELAYS_MS) ? this.RETRY_DELAYS_MS : RETRY_DELAYS_MS;

        for (let attempt = 0; attempt <= maxRetries; attempt += 1) {
            if (signal && signal.aborted) throw createAbortError();

            try {
                const {response, data, sha256} = await fetchJsonWithDeadline(url, signal, this.FETCH_TIMEOUT_MS, expectedVersion);
                if (!response.ok) {
                    const statusError = createHttpDataError(response.status);
                    if (!statusError.retryable) throw statusError;
                    lastError = statusError;
                } else {
                    const dataset = cacheKey === '__search_index__' ? validateSearchIndex(data, this) : validateDataset(data);
                    if (expectedVersion && sha256 !== expectedVersion) {
                        throw createDataError('SEARCH_VERSION', '資料版本已有更新，請按「重新載入」取得一致的搜尋資料。', {retryable: false});
                    }
                    return dataset;
                }
            } catch (error) {
                if (isAbortError(error, signal)) throw createAbortError();
                const normalized = normalizeDataError(error);
                if (normalized.retryable === false) {
                    normalized.attempts = attempt + 1;
                    throw normalized;
                }
                lastError = normalized;
            }

            if (attempt < maxRetries) {
                await waitWithAbort(
                    retryDelays[attempt] ?? retryDelays[retryDelays.length - 1] ?? 0,
                    signal
                );
            }
        }

        const finalError = lastError || createDataError(
            'UNKNOWN',
            '載入資料時發生未預期錯誤，請重試；若持續發生，請聯絡維護者。',
            {retryable: false}
        );
        finalError.attempts = maxRetries + 1;
        throw finalError;
    },

    getDataset(cacheKey, signal) {
        if (signal && signal.aborted) return Promise.reject(createAbortError());
        const now = Date.now();
        const version = this.quarterVersions[cacheKey] || this.dataVersion;
        const cached = this.dataCache[cacheKey];
        if (
            cached &&
            cached.version === (this.quarterVersions[cacheKey] || this.dataVersion) &&
            Number.isFinite(cached.cachedAt) &&
            now - cached.cachedAt < this.DATA_CACHE_TTL_MS
        ) {
            return raceWithAbort(Promise.resolve(cached), signal);
        }

        const pendingState = getPendingRequestState(this);
        let pendingToken = this._pendingDataRequests.get(cacheKey);
        let pending = pendingToken ? pendingState.get(pendingToken) : null;
        if (pending && (pending.isAborted() || pending.version !== version)) {
            pending.abort();
            this._pendingDataRequests.delete(cacheKey);
            pendingState.delete(pendingToken);
            pending = null;
        }
        if (!pending) {
            const requestController = new AbortController();
            const requestToken = Symbol(`data:${cacheKey}`);
            const entry = {
                token: requestToken,
                version,
                promise: null,
                subscribers: new Set(),
                settled: false,
                isAborted: () => requestController.signal.aborted,
                abort: () => requestController.abort()
            };
            entry.promise = this.fetchDatasetFromNetwork(cacheKey, requestController.signal)
                .then(data => {
                    const dataset = {...data, version: entry.version, cachedAt: Date.now()};
                    if (!requestController.signal.aborted && entry.version === (this.quarterVersions[cacheKey] || this.dataVersion)) {
                        this.dataCache[cacheKey] = dataset;
                    }
                    return dataset;
                })
                .finally(() => {
                    entry.settled = true;
                    const currentToken = this._pendingDataRequests.get(cacheKey);
                    if (currentToken === requestToken) {
                        this._pendingDataRequests.delete(cacheKey);
                    }
                    pendingState.delete(requestToken);
                });
            pendingState.set(requestToken, entry);
            this._pendingDataRequests.set(cacheKey, requestToken);
            pending = entry;
        }

        // Keep shared requests only while a consumer still needs them.
        return subscribeToDataset(pending, signal);
    },

    setLastUpdateTime(generatedAt) {
        if (!generatedAt) {
            this.lastUpdateTime = '';
            return;
        }
        const date = new Date(generatedAt);
        if (Number.isNaN(date.getTime())) {
            this.lastUpdateTime = '';
            return;
        }
        this.lastUpdateTime = `更新於 ${date.getFullYear()}/${date.getMonth() + 1}/${date.getDate()} ${date.getHours()}:${date.getMinutes()}`;
    },

    scheduleScroll(requestId, shouldRestoreScroll) {
        if (!this.isCurrentLoad(requestId)) return;

        const scroll = () => {
            if (!this.isCurrentLoad(requestId)) return;
            if (shouldRestoreScroll) {
                const savedPos = parseInt(this.readStorage(this.STORAGE_KEYS.SCROLL, '0'), 10);
                if (Number.isFinite(savedPos) && savedPos > 0) {
                    setTimeout(() => {
                        if (!this.isCurrentLoad(requestId)) return;
                        window.scrollTo({top: savedPos, behavior: 'auto'});
                    }, 100);
                }
            } else {
                window.scrollTo({top: 0, behavior: 'auto'});
            }
        };

        if (typeof this.$nextTick === 'function') {
            this.$nextTick(scroll);
        } else {
            scroll();
        }
    },

    reloadApplication() {
        const url = new URL(window.location.href);
        url.searchParams.set('_reload', Date.now());
        url.hash = new URLSearchParams({
            animeSearch: this.searchKeyword, day: this.filterDay, status: this.filterStatus,
        }).toString();
        window.location.replace(url.href);
    },

    restoreReloadedSearch() {
        const url = new URL(window.location.href || window.location.origin);
        if (!url.searchParams.has('_reload')) return;
        const state = new URLSearchParams(url.hash.slice(1));
        if (!state.has('animeSearch')) return;
        this.searchKeyword = state.get('animeSearch');
        const day = state.get('day');
        const status = state.get('status');
        if (Object.hasOwn(BROADCAST_DAY_LABELS, day)) this.filterDay = day;
        if (Object.hasOwn(AIRING_STATUS_LABELS, status)) this.filterStatus = status;
        url.searchParams.delete('_reload');
        url.hash = '';
        window.history.replaceState(window.history.state, '', url);
    },

    async loadData(shouldRestoreScroll = false, refreshRelease = false, options = {}) {
        if (!this.year || !this.season) return;

        const requestId = this._loadRequestId + 1;
        this._loadRequestId = requestId;
        if (this._activeLoadAbort) this._activeLoadAbort();
        const controller = new AbortController();
        const abortLoad = () => controller.abort();
        this._activeLoadAbort = abortLoad;

        const searchingAll = this.searchKeyword.trim().length > 0;
        const {limit = SEARCH_PAGE_SIZE, reuseIndex = false, focusFrom = null} = options;
        if (limit === SEARCH_PAGE_SIZE) this.visibleCount = limit;
        const cacheKey = searchingAll ? '__all_quarters__' : `${this.year}_${this.season}`;
        const previousCacheKey = this._activeCacheKey;
        const keepPreviousData = previousCacheKey === cacheKey && (this.rawAnimeList.length > 0 || Boolean(this.searchIndex));
        this._activeCacheKey = cacheKey;
        this.writeStorage(this.STORAGE_KEYS.YEAR, this.year);
        this.writeStorage(this.STORAGE_KEYS.SEASON, this.season);
        this.loading = true;
        this.loadingMore = searchingAll && limit > SEARCH_PAGE_SIZE && keepPreviousData;
        this.loadError = null;
        this._failedSearchOptions = undefined;
        if (!keepPreviousData) {
            this.rawAnimeList = [];
            this.searchIndex = null;
            this._searchIndexError = null;
            this.lastUpdateTime = '';
        }

        let fetchingIndex = false;
        try {
            if (refreshRelease) {
                const {response, data} = await fetchJsonWithDeadline('release.json?refresh=' + Date.now(), controller.signal, this.FETCH_TIMEOUT_MS);
                if (!this.isCurrentLoad(requestId) || controller.signal.aborted) return;
                const versions = Object.entries(data?.quarter_versions || {});
                if (!response.ok || data?.schema_version !== 1 || !/^[a-f0-9]{16}$/.test(data.data_version) ||
                    typeof data.build_version !== 'string' || !data.build_version || !versions.length ||
                    versions.some(([key, hash]) => !/^\d{4}_[冬春夏秋]$/.test(key) || !/^[a-f0-9]{64}$/.test(hash))) {
                    throw createDataError('SEARCH_SCHEMA', '無法取得完整的新版搜尋資料，請稍後重試。', {retryable: false});
                }
                const quarters = Object.entries(this.availableData).flatMap(([year, seasons]) => seasons.map(season => `${year}_${season}`));
                if (data.build_version !== this.buildVersion || versions.length !== quarters.length ||
                    quarters.some(key => !Object.hasOwn(data.quarter_versions, key))) {
                    this.reloadApplication();
                    return;
                }
                this.dataVersion = data.data_version;
                this.quarterVersions = data.quarter_versions;
                this.dataCache = {};
            }
            let index = null;
            let dataset;
            if (searchingAll) {
                const usePreviousIndex = reuseIndex && !refreshRelease &&
                    this.searchIndex?.data_version === this.dataVersion;
                fetchingIndex = !usePreviousIndex;
                index = usePreviousIndex
                    ? this.searchIndex : await this.getDataset('__search_index__', controller.signal);
                fetchingIndex = false;
                const matches = this.searchMatches(index).slice(0, limit);
                const previousCards = reuseIndex && index === this.searchIndex ? this.rawAnimeList : [];
                const cards = await this.loadSearchCards(matches, controller.signal, previousCards);
                dataset = {anime_list: cards, generated_at: index.generated_at};
            } else {
                dataset = await this.getDataset(cacheKey, controller.signal);
            }
            if (!this.isCurrentLoad(requestId)) return;
            if (!reuseIndex || refreshRelease || index !== this.searchIndex) this._searchIndexError = null;
            this.loadError = this._searchIndexError;
            this.searchIndex = index;
            this.rawAnimeList = dataset.anime_list;
            this.visibleCount = limit;
            this.setLastUpdateTime(dataset.generated_at);
            if (focusFrom !== null) {
                this.$nextTick(() => {
                    if (!this.isCurrentLoad(requestId)) return;
                    document.querySelectorAll('.anime-card .title-copy')[focusFrom]?.focus();
                });
            }
        } catch (error) {
            if (!this.isCurrentLoad(requestId) || isAbortError(error, controller.signal)) return;
            const safeError = describeDataError(error, keepPreviousData);
            this.loadError = safeError;
            if (fetchingIndex && keepPreviousData) this._searchIndexError = safeError;
            if (searchingAll && reuseIndex) this._failedSearchOptions = options;
            console.error('[資料載入錯誤]', {
                code: safeError.code,
                status: error && error.status ? error.status : null,
                attempts: error && error.attempts ? error.attempts : 1,
            });
        } finally {
            if (!this.isCurrentLoad(requestId)) return;
            this.loading = false;
            this.loadingMore = false;
            if (this._activeLoadAbort === abortLoad) this._activeLoadAbort = null;
            if (!reuseIndex) this.scheduleScroll(requestId, shouldRestoreScroll);
        }
    },

    retryLoad() {
        if (this.loading) return;
        return this.loadData(false, ['SEARCH_SCHEMA', 'SEARCH_VERSION'].includes(this.loadError?.code), this._failedSearchOptions);
    }
};
