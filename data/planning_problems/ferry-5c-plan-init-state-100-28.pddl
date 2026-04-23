;;; Ferry problem

(define (problem ferry-5c-plan-init-state-100-28)
(:domain ferry)

(:objects 
c0 c1 c2 c3 c4 - car
          p0 p1 p2 p3 p4 - port)

(:init
    (empty)
    (at c0 p3)
    (at c1 p4)
    (at c2 p4)
    (at c3 p0)
    (at c4 p1)
    (at-ferry p2)
)

(:goal
    (and
        (at c0 p2)
        (at c1 p3)
        (at c2 p1)
        (at c3 p3)
        (at c4 p3)
    )
)
)
