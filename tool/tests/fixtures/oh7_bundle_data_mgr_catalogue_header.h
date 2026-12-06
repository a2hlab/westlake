    bool UpdateQuickFixInnerBundleInfo(const std::string &bundleName, const InnerBundleInfo &innerBundleInfo);

    void NotifyBundleEventCallback(const EventFwk::CommonEventData &eventData) const;

    const std::map<std::string, InnerBundleInfo> GetAllInnerBundleInfos() const
    {
        std::shared_lock<std::shared_mutex> lock(bundleInfoMutex_);
        return bundleInfos_;
    }

    void DefragMemory();
