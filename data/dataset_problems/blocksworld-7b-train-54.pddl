

(define (problem BW-rand-7)
(:domain blocksworld)

(:objects b1 b2 b3 b4 b5 b6 b7  - block)

(:init
(handempty)
(ontable b1)
(ontable b2)
(on b3 b5)
(ontable b4)
(ontable b5)
(ontable b6)
(ontable b7)
(clear b1)
(clear b2)
(clear b3)
(clear b4)
(clear b6)
(clear b7)
)

(:goal
(and
(on b1 b7)
(on b2 b3)
(on b4 b2)
(on b7 b6))
)
)


