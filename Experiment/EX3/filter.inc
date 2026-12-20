            if (std::getenv("KAMOME_FREE_SPACE")) {
                static kamome::FreeSpace grid;
                grid.begin(Measures.lidar_beg_time);
                const auto origin=pos_lid;
                const auto n=feats_down_body->size();
                std::vector<uint8_t> rejected(n);
                size_t removed=0;
                for(size_t i=0;i<n;++i){
                    PointType p;
                    pointBodyToWorld(&feats_down_body->points[i],&p);
                    if(!std::isfinite(p.x)||!std::isfinite(p.y)||!std::isfinite(p.z)
                       || std::max({std::abs(p.x),std::abs(p.y),std::abs(p.z)})>100000) return;
                    auto id=kamome::FreeSpace::key(p.x,p.y,p.z);
                    if(grid.suspect(id)) { rejected[i]=1; ++removed; }
                    else grid.cells[id].last_surface=grid.frame;
                }
                if(removed*3>n || n-removed<50) {
                    RCLCPP_WARN(this->get_logger(),"insufficient static support %zu/%zu",n-removed,n);
                    return;
                }
                size_t keep=0;
                for(size_t i=0;i<n;++i){
                    if(rejected[i]) continue;
                    PointType p;
                    pointBodyToWorld(&feats_down_body->points[i],&p);
                    grid.ray(origin(0),origin(1),origin(2),p.x-origin(0),p.y-origin(1),p.z-origin(2));
                    if(keep!=i) feats_down_body->points[keep]=feats_down_body->points[i];
                    ++keep;
                }
                feats_down_body->resize(keep);
                if(grid.frame%10==0)
                    RCLCPP_INFO(this->get_logger(),"free-space rejected=%zu total=%zu",removed,n);
            }
